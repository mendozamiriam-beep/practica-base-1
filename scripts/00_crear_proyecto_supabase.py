"""Paso 0. Crea el proyecto «practica-base-1» en Supabase con la llave personal (SUPABASE_ACCESS_TOKEN del .env)
y llena en el .env la conexión a la base (SUPABASE_DB_URL) y la llave pública (SUPABASE_PUBLISHABLE_KEY).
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


def main():
    env = leer_env()
    if env.get("SUPABASE_DB_URL"):
        print("El .env ya tiene SUPABASE_DB_URL: no se crea ningún proyecto.")
        return
    token = env.get("SUPABASE_ACCESS_TOKEN", "")
    if not token.startswith("sbp_"):
        sys.exit("Falta la llave personal en el .env (SUPABASE_ACCESS_TOKEN, empieza con sbp_).")

    r = api("GET", "/organizations", token)
    if r.status_code == 401:
        sys.exit("Supabase rechazó la llave personal (401). Genera otra en supabase.com/dashboard/account/tokens.")
    r.raise_for_status()
    orgs = r.json()
    if not orgs:
        sys.exit("Tu cuenta de Supabase no tiene organizaciones. Crea una en el panel y vuelve a correr este paso.")
    org = orgs[0]
    print(f"Organización: {org.get('name')} ({len(orgs)} en total; se usa la primera)")

    proyectos = api("GET", "/projects", token).json()
    existente = [p for p in proyectos if p.get("name") == NOMBRE]
    if existente:
        sys.exit(f"Ya existe un proyecto «{NOMBRE}» (ref {existente[0]['id']}), pero no tengo su contraseña. "
                 "Bórralo en el panel o pega su conexión en SUPABASE_DB_URL.")

    clave = secrets.token_urlsafe(24)  # letras, números, - y _
    org_ref = org.get("slug") or org.get("id")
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

    llave = None
    for i in range(30):
        r = api("GET", f"/projects/{ref}/api-keys", token, params={"reveal": "false"})
        if r.status_code == 200:
            llaves = r.json()
            pub = [k for k in llaves if k.get("type") == "publishable"] or [k for k in llaves if k.get("name") == "anon"]
            if pub and pub[0].get("api_key"):
                llave = pub[0]["api_key"]
                break
        time.sleep(10)
    if not llave:
        sys.exit("No pude leer la llave pública del proyecto. Vuelve a intentar en unos minutos.")

    escribir_env({"SUPABASE_DB_URL": url, "SUPABASE_PUBLISHABLE_KEY": llave})
    print(f"Listo: .env actualizado (conexión por {host}, llave pública {llave[:15]}…).")
    print(f"Panel del proyecto: https://supabase.com/dashboard/project/{ref}")


if __name__ == "__main__":
    main()
