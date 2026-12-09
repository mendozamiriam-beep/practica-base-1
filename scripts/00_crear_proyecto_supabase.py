"""Paso 0. Busca (o crea) el proyecto «practica-base-1» en Supabase con la llave personal (SUPABASE_ACCESS_TOKEN del .env)
y llena en el .env SUPABASE_PROJECT_REF y la llave pública (SUPABASE_PUBLISHABLE_KEY).
- Si el proyecto ya existe (creado en el panel), lo usa: el paso 2 subirá los datos por la API de Supabase, sin contraseña.
- Si no existe, lo crea con una contraseña nueva y además llena SUPABASE_DB_URL (conexión directa a la base).
Nunca imprime contraseñas ni llaves. Si el .env ya tiene SUPABASE_DB_URL, no crea nada.
Uso: python scripts/00_crear_proyecto_supabase.py [region]   (región por omisión: us-east-1)
"""
import os, sys, time, secrets
import requests

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENV = os.path.join(RAIZ, ".env")
API = "https://api.supabase.com/v1"
NOMBRE = "practica-base-1"
REGION = sys.argv[1] if len(sys.argv) > 1 else "us-east-1"


def leer_env():
    env = {}
    with open(ENV, encoding="utf-8-sig") as f:
        for linea in f:
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                k, v = linea.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def escribir_env(valores):
    """Cambia solo las líneas indicadas; deja comentarios y demás valores como están."""
    with open(ENV, encoding="utf-8-sig") as f:
        lineas = f.read().split("\n")
    pendientes = dict(valores)
    for i, l in enumerate(lineas):
        k = l.split("=", 1)[0].strip()
        if k in pendientes and not l.lstrip().startswith("#"):
            lineas[i] = f"{k}={pendientes.pop(k)}"
    lineas += [f"{k}={v}" for k, v in pendientes.items()]
    with open(ENV, "w", encoding="utf-8") as f:
        f.write("\n".join(lineas))


def api(metodo, ruta, token, **kw):
    h = {"Authorization": f"Bearer {token}", "User-Agent": "practica-base-1-script", "Accept": "application/json"}
    r = requests.request(metodo, API + ruta, headers=h, timeout=60, **kw)
    return r


def llave_publica(ref, token):
    """Llave «publishable» (sb_publishable_…) del proyecto; si no hay, la «anon» antigua. Ambas son públicas por diseño."""
    for i in range(30):
        r = api("GET", f"/projects/{ref}/api-keys", token, params={"reveal": "false"})
        if r.status_code == 200:
            llaves = r.json()
            pub = [k for k in llaves if k.get("type") == "publishable"] or [k for k in llaves if k.get("name") == "anon"]
            if pub and pub[0].get("api_key") and "·" not in pub[0]["api_key"]:
                return pub[0]["api_key"]
        time.sleep(10)
    sys.exit("No pude leer la llave pública del proyecto. Vuelve a intentar en unos minutos.")


def main():
    env = leer_env()
    if env.get("SUPABASE_DB_URL"):
        print("El .env ya tiene SUPABASE_DB_URL: no se crea ningún proyecto.")
        return
    token = env.get("SUPABASE_ACCESS_TOKEN", "")
    if not token.startswith("sbp_"):
        sys.exit("Falta la llave personal en el .env (SUPABASE_ACCESS_TOKEN, empieza con sbp_).")

    r = api("GET", "/projects", token)
    if r.status_code == 401:
        sys.exit("Supabase rechazó la llave personal (401). Genera otra en supabase.com/dashboard/account/tokens.")
    r.raise_for_status()
    proyectos = r.json()
    existente = [p for p in proyectos if p.get("name") == NOMBRE]
    if existente:
        ref = existente[0]["id"]
        print(f"Ya existe el proyecto «{NOMBRE}» (ref {ref}, región {existente[0].get('region')}): se usa ese.")
        llave = llave_publica(ref, token)
        escribir_env({"SUPABASE_PROJECT_REF": ref, "SUPABASE_PUBLISHABLE_KEY": llave})
        print(f"Listo: .env actualizado (proyecto {ref}, llave pública {llave[:15]}…). Los datos se subirán por la API.")
        return

    # Crear: se necesita la organización (la llave debe tener permiso organizations_read, o haber otro proyecto).
    r = api("GET", "/organizations", token)
    if r.status_code == 200 and r.json():
        org_ref = r.json()[0].get("slug") or r.json()[0].get("id")
    elif proyectos:
        org_ref = proyectos[0].get("organization_slug") or proyectos[0].get("organization_id")
    else:
        sys.exit("No puedo ver tus organizaciones con esta llave. Crea el proyecto «practica-base-1» en el panel "
                 "de Supabase y vuelve a correr este paso.")

    clave = secrets.token_urlsafe(24)  # letras, números, - y _
    cuerpo = {"name": NOMBRE, "db_pass": clave, "region": REGION}
    r = None
    for variante in ({"organization_slug": org_ref}, {"organization_id": org_ref}):
        r = api("POST", "/projects", token, json={**cuerpo, **variante})
        if r.status_code < 300:
            break
    if r.status_code >= 300:
        sys.exit(f"Supabase no creó el proyecto (HTTP {r.status_code}): {r.text[:400]}")
    ref = r.json()["id"]
    # La contraseña se guarda en el .env de inmediato, para no perderla si algo falla después.
    escribir_env({"SUPABASE_DB_PASSWORD": clave, "SUPABASE_PROJECT_REF": ref})
    print(f"Proyecto creado: {NOMBRE} (ref {ref}, región {REGION}). Esperando a que esté listo…")

    for i in range(60):  # hasta ~10 minutos
        estado = api("GET", f"/projects/{ref}", token).json().get("status")
        if estado == "ACTIVE_HEALTHY":
            break
        time.sleep(10)
    else:
        sys.exit(f"El proyecto sigue en estado «{estado}». Vuelve a correr este paso en unos minutos.")
    print("Proyecto listo.")

    pooler = None
    for i in range(30):
        r = api("GET", f"/projects/{ref}/config/database/pooler", token)
        if r.status_code == 200 and r.json():
            datos = r.json()
            datos = datos if isinstance(datos, list) else [datos]
            prim = [d for d in datos if d.get("database_type", "PRIMARY") == "PRIMARY"] or datos
            pooler = prim[0]
            break
        time.sleep(10)
    if not pooler:
        sys.exit("No pude leer la conexión «pooler» del proyecto. Vuelve a intentar en unos minutos.")
    host, user = pooler["db_host"], pooler.get("db_user") or f"postgres.{ref}"
    url = f"postgresql://{user}:{clave}@{host}:5432/{pooler.get('db_name', 'postgres')}"  # 5432 = modo sesión

    llave = llave_publica(ref, token)
    escribir_env({"SUPABASE_DB_URL": url, "SUPABASE_PUBLISHABLE_KEY": llave})
    print(f"Listo: .env actualizado (conexión por {host}, llave pública {llave[:15]}…).")
    print(f"Panel del proyecto: https://supabase.com/dashboard/project/{ref}")


if __name__ == "__main__":
    main()
