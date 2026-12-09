"""Paso 2. Sube los CSV de datos/ a Supabase, crea las tablas de cifras resumidas y lo verifica todo.
Dos formas de conectarse (se elige sola según el .env):
  - SUPABASE_DB_URL                              → conexión directa a la base (rápida; todo en una sola transacción).
  - SUPABASE_ACCESS_TOKEN + SUPABASE_PROJECT_REF → API de Supabase (no necesita la contraseña de la base).
Nunca imprime contraseñas ni llaves.
Uso: python scripts/02_cargar_supabase.py                    (carga, crea resúmenes y función del tablero, y verifica)
     python scripts/02_cargar_supabase.py --sin-carga        (no vuelve a subir los datos: rehace resúmenes y función, y verifica)
     python scripts/02_cargar_supabase.py --solo-verificar   (solo verifica lo que ya está en Supabase)
"""
import os, sys, csv, re, time, json
from decimal import Decimal
import requests

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLAS = [("pensionados", "pensionados.csv"), ("pensionados_sheet2", "pensionados_sheet2.csv"),
          ("whatsapp_verificacion", "whatsapp_verificacion.csv")]
PRIVADAS = [t for t, _ in TABLAS]


def leer_env():
    env = {}
    with open(os.path.join(RAIZ, ".env"), encoding="utf-8-sig") as f:
        for linea in f:
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                k, v = linea.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env


def leer_sql(archivo):
    with open(os.path.join(RAIZ, "sql", archivo), encoding="utf-8") as f:
        return f.read()


class BaseDirecta:
    """Conexión directa con contraseña (psycopg2). Todo queda en una transacción: si algo falla, no se guarda nada."""

    def __init__(self, url):
        import psycopg2
        self.pg = psycopg2
        m = re.match(r"^postgres(?:ql)?://([^:]+):(.*)@([^@/:]+):(\d+)/([^?]+)", url)
        if not m:
            sys.exit("SUPABASE_DB_URL no tiene el formato postgresql://usuario:contraseña@host:puerto/postgres.")
        user, pwd, host, port, db = m.groups()
        if "[YOUR-PASSWORD]" in pwd or not pwd:
            sys.exit("Falta poner tu contraseña en lugar de [YOUR-PASSWORD] en el archivo .env.")
        self.ref = user.split(".", 1)[1] if "." in user else (host.split(".")[1] if host.startswith("db.") else "?")
        print(f"Modo: conexión directa (proyecto {self.ref}, servidor {host})")
        for intento in range(1, 13):  # un proyecto recién creado tarda unos minutos en aceptar conexiones
            try:
                self.con = psycopg2.connect(host=host, port=int(port), dbname=db, user=user, password=pwd,
                                            sslmode="require", connect_timeout=20)
                break
            except psycopg2.OperationalError as e:
                if intento == 12:
                    raise
                print(f"  intento {intento}: aún no conecta ({str(e).strip().splitlines()[0][:120]}); reintento en 20 s")
                time.sleep(20)
        self.cur = self.con.cursor()

    def sql(self, q):
        self.cur.execute(q)
        return self.cur.fetchall() if self.cur.description else []

    def cargar(self, tabla, ruta):
        with open(ruta, encoding="utf-8", newline="") as f:
            cols = next(csv.reader(f))
            f.seek(0)
            self.cur.copy_expert(f'copy public.{tabla} ({", ".join(cols)}) from stdin with (format csv, header true)', f)

    def terminar(self, ok):
        (self.con.commit if ok else self.con.rollback)()
        self.con.close()
        return "guardado" if ok else "NO se guardó nada (se deshizo la carga)"


class BaseAPI:
    """API de administración de Supabase (POST /v1/projects/{ref}/database/query). No usa la contraseña de la base."""

    LOTE_BYTES = 400_000

    def __init__(self, ref, token):
        self.ref, self.url = ref, f"https://api.supabase.com/v1/projects/{ref}/database/query"
        self.h = {"Authorization": f"Bearer {token}", "User-Agent": "practica-base-1-script", "Accept": "application/json"}
        print(f"Modo: API de Supabase (proyecto {ref})")

    def sql(self, q):
        for intento in range(1, 6):
            r = requests.post(self.url, headers=self.h, json={"query": q}, timeout=180)
            if r.status_code == 429 or r.status_code >= 500:
                time.sleep(5 * intento)
                continue
            if r.status_code >= 300:
                raise RuntimeError(f"Supabase respondió HTTP {r.status_code}: {r.text[:300]}")
            return [tuple(d.values()) for d in (r.json() or [])]
        raise RuntimeError(f"Supabase no respondió bien tras 5 intentos (HTTP {r.status_code}).")

    @staticmethod
    def literal(v):
        return "null" if v == "" else "'" + v.replace("'", "''") + "'"

    def cargar(self, tabla, ruta):
        with open(ruta, encoding="utf-8", newline="") as f:
            lector = csv.reader(f)
            cols = next(lector)
            cabeza = f'insert into public.{tabla} ({", ".join(cols)}) values\n'
            lote, tam, enviados = [], 0, 0
            for fila in lector:
                v = "(" + ",".join(self.literal(x) for x in fila) + ")"
                lote.append(v); tam += len(v)
                if tam >= self.LOTE_BYTES:
                    self.sql(cabeza + ",\n".join(lote)); enviados += len(lote)
                    print(f"    {tabla}: {enviados:,} filas…", end="\r")
                    lote, tam = [], 0
            if lote:
                self.sql(cabeza + ",\n".join(lote)); enviados += len(lote)
            print(f"    {tabla}: {enviados:,} filas enviadas")

    def terminar(self, ok):
        return "guardado" if ok else "las tablas quedaron cargadas pero NO pasaron la verificación: revisar antes de usarlas"


def main():
    env = leer_env()
    if env.get("SUPABASE_DB_URL"):
        base = BaseDirecta(env["SUPABASE_DB_URL"])
    elif env.get("SUPABASE_ACCESS_TOKEN") and env.get("SUPABASE_PROJECT_REF"):
        base = BaseAPI(env["SUPABASE_PROJECT_REF"], env["SUPABASE_ACCESS_TOKEN"])
    else:
        sys.exit("Falta SUPABASE_DB_URL, o SUPABASE_ACCESS_TOKEN + SUPABASE_PROJECT_REF, en el .env (corre antes el paso 0).")

    solo_verificar = "--solo-verificar" in sys.argv
    cargar = not solo_verificar and "--sin-carga" not in sys.argv
    if cargar:
        base.sql(leer_sql("01_tablas.sql")); print("  SQL aplicado: 01_tablas.sql")
    filas = {}
    for tabla, archivo in TABLAS:
        ruta = os.path.join(RAIZ, "datos", archivo)
        if cargar:
            base.cargar(tabla, ruta)
        with open(ruta, encoding="utf-8", newline="") as f:
            filas[tabla] = list(csv.DictReader(f))
    if not solo_verificar:
        for archivo in ["02_resumenes.sql", "03_tablero.sql"]:
            base.sql(leer_sql(archivo)); print("  SQL aplicado:", archivo)

    # --- Verificación: lo que quedó en Supabase debe ser idéntico a los CSV ---
    errores = []
    def check(nombre, esperado, obtenido):
        ok = esperado == obtenido
        print(f"  {'OK ' if ok else 'ERROR'} {nombre}: esperado {esperado} | en Supabase {obtenido}")
        if not ok: errores.append(nombre)

    pen, wa = filas["pensionados"], filas["whatsapp_verificacion"]
    for tabla in PRIVADAS:
        check(f"filas {tabla}", len(filas[tabla]), int(base.sql(f"select count(*) from public.{tabla}")[0][0]))
    s_neto, s_imp, tel10, dom = base.sql(
        "select sum(neto_pagar)::text as s_neto, sum(importe_pen)::text as s_imp, "
        "count(*) filter (where telefono_10_digitos) as tel10, count(*) filter (where tiene_domicilio) as dom "
        "from public.pensionados")[0]
    check("suma neto_pagar", sum(Decimal(r["neto_pagar"]) for r in pen if r["neto_pagar"]).quantize(Decimal("0.01")), Decimal(s_neto))
    check("suma importe_pen", sum(Decimal(r["importe_pen"]) for r in pen if r["importe_pen"]).quantize(Decimal("0.01")), Decimal(s_imp))
    check("marca telefono_10_digitos", sum(1 for r in pen if r["telefono_10_digitos"] == "True"), int(tel10))
    check("marca tiene_domicilio", sum(1 for r in pen if r["tiene_domicilio"] == "True"), int(dom))
    # Ningún dato que identifique a una persona debe existir en Supabase
    sensibles = base.sql(
        "select table_name || '.' || column_name as c from information_schema.columns "
        "where table_schema = 'public' and column_name in ('nss', 'curp', 'nombre', 'paterno', 'materno', 'telefono', "
        "'columna1', 'calle', 'tipo_de_via', 'calle2', 'calle01', 'calle3', 'calle5', 'calle4', 'colonia', 'numero') order by 1")
    check("columnas con datos personales en Supabase", [], [c for (c,) in sensibles])
    esperado = {}
    for r in wa:
        k = (int(r["hoja"]), r["status"]); esperado[k] = esperado.get(k, 0) + 1
    obtenido = {(int(h), s): int(n) for h, s, n in base.sql(
        "select hoja, status, count(*) from public.whatsapp_verificacion group by 1, 2 order by 1, 2")}
    check("WhatsApp por hoja y estatus", dict(sorted(esperado.items())), obtenido)
    check("resumen_general.registros", len(pen), int(base.sql("select registros from public.resumen_general")[0][0]))
    check("suma resumen_delegacion", len(pen), int(base.sql("select sum(registros) from public.resumen_delegacion")[0][0]))

    # --- Función del tablero: mismas cifras que los resúmenes, y montos ocultos en grupos chicos ---
    tab = json.loads(base.sql("select public.tablero()::text as t")[0][0])
    check("tablero(): registros", len(pen), tab["general"]["registros"])
    check("tablero(): suma por delegación", len(pen), sum(d["registros"] for d in tab["por_delegacion"]))
    check("tablero(): suma por rango", len(pen), sum(d["registros"] for d in tab["por_rango"]))
    med = base.sql("select neto_mediana::text as m from public.resumen_general")[0][0]
    check("tablero(): mediana neta = resumen_general", Decimal(med), Decimal(str(tab["general"]["neto_mediana"])))
    chico = json.loads(base.sql("select public.tablero(p_tipo => 'INVALIDEZ CUENTA INDIVIDUAL')::text as t")[0][0])
    check("tablero(grupo de 1): solo el conteo (sin montos, sexo, rangos ni delegaciones)", (1, None, None, None, None),
          (chico["general"]["registros"], chico["general"]["neto_mediana"], chico["general"]["mujeres"],
           chico["por_rango"], chico["por_delegacion"]))
    # La gráfica de tipos no aplica su propio filtro: muestra el desglose nacional (31,619 registros), que sí es válido.
    check("tablero(grupo de 1): tipos = desglose nacional", len(pen), sum(d["registros"] for d in chico["por_tipo"]))
    mujeres_cdmx = base.sql("select count(*) as n from public.pensionados where ent_pen_des = 'DELEGACION EN LA ZONA ORIENTE DEL D.F.' and sexo = 'MUJER'")[0][0]
    filtro = json.loads(base.sql("select public.tablero(p_delegacion => 'DELEGACION EN LA ZONA ORIENTE DEL D.F.', p_sexo => 'MUJER')::text as t")[0][0])
    check("tablero(CDMX oriente, mujeres): registros", int(mujeres_cdmx), filtro["general"]["registros"])
    med_m = base.sql("select percentile_cont(0.5) within group (order by neto_pagar)::numeric(12,2)::text as m "
                     "from public.pensionados where sexo = 'MUJER'")[0][0]
    check("tablero(CDMX oriente, mujeres): mediana del país (mujeres, sin filtro de delegación)",
          Decimal(med_m), Decimal(str(filtro["neto_mediana_pais"])))

    # --- Candado (1): permisos dentro de la base ---
    for tabla in PRIVADAS:
        rls, lee_anon, lee_auth = base.sql(
            f"select c.relrowsecurity as rls, has_table_privilege('anon', c.oid, 'select') as anon, "
        f"has_table_privilege('authenticated', c.oid, 'select') as auth "
            f"from pg_class c where c.oid = 'public.{tabla}'::regclass")[0]
        check(f"candado {tabla} (seguridad por filas, sin permiso público)", (True, False, False), (rls, lee_anon, lee_auth))
    ok = not errores
    print("Base de datos:", base.terminar(ok))

    # --- Candado (2): prueba real, como la haría la página, con la llave pública ---
    llave = env.get("SUPABASE_PUBLISHABLE_KEY", "")
    if llave and ok:
        url = f"https://{base.ref}.supabase.co/rest/v1/"
        h = {"apikey": llave, "Accept": "application/json"}
        if llave.startswith("eyJ"): h["Authorization"] = f"Bearer {llave}"
        for intento in range(6):  # la API pública tarda unos segundos en ver las tablas nuevas
            r = requests.get(url + "resumen_delegacion?select=registros", headers=h, timeout=30)
            if r.status_code == 200 and r.json(): break
            time.sleep(5)
        check("la llave pública SÍ lee resumen_delegacion (suma de registros)", len(pen),
              sum(x["registros"] for x in r.json()) if r.status_code == 200 else f"HTTP {r.status_code}")
        r = requests.post(url + "rpc/tablero", headers={**h, "Content-Type": "application/json"}, json={}, timeout=60)
        check("la llave pública SÍ usa la función del tablero (registros)", len(pen),
              r.json()["general"]["registros"] if r.status_code == 200 else f"HTTP {r.status_code}")
        for tabla in PRIVADAS:
            r = requests.get(url + f"{tabla}?select=*&limit=1", headers=h, timeout=30)
            bloqueada = r.status_code in (401, 403, 404) or (r.status_code == 200 and r.json() == [])
            check(f"la llave pública NO lee {tabla}", True, bloqueada)
            if not bloqueada: print(f"    respuesta: HTTP {r.status_code}")
    elif not llave:
        print("  (sin SUPABASE_PUBLISHABLE_KEY en el .env: se omite la prueba con la llave pública)")

    if errores:
        sys.exit(f"Se encontraron {len(errores)} diferencias: {errores}")
    print(f"\nListo. Datos guardados y verificados en Supabase. URL del proyecto: https://{base.ref}.supabase.co")


if __name__ == "__main__":
    main()
