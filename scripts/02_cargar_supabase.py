"""Paso 2. Sube los CSV de datos/ a Supabase y crea las tablas de cifras resumidas.
Lee la conexión del archivo .env (SUPABASE_DB_URL). Nunca imprime la contraseña.
Uso: python scripts/02_cargar_supabase.py
"""
import os, sys, csv, re, time
from decimal import Decimal
import psycopg2

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

def leer_env():
    env = {}
    with open(os.path.join(RAIZ, ".env"), encoding="utf-8-sig") as f:
        for linea in f:
            linea = linea.strip()
            if linea and not linea.startswith("#") and "=" in linea:
                k, v = linea.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    return env

def conectar(url):
    # Separa la cadena a mano para aceptar contraseñas con símbolos.
    m = re.match(r"^postgres(?:ql)?://([^:]+):(.*)@([^@/:]+):(\d+)/([^?]+)", url)
    if not m:
        sys.exit("La cadena SUPABASE_DB_URL del archivo .env no tiene el formato esperado (postgresql://usuario:contraseña@host:puerto/postgres).")
    user, pwd, host, port, db = m.groups()
    if "[YOUR-PASSWORD]" in pwd or not pwd:
        sys.exit("Falta poner tu contraseña en lugar de [YOUR-PASSWORD] en el archivo .env.")
    ref = user.split(".", 1)[1] if "." in user else (host.split(".")[1] if host.startswith("db.") else "?")
    print(f"Conectando a Supabase (proyecto {ref}, servidor {host})…")
    # Un proyecto recién creado puede tardar unos minutos en aceptar conexiones: se reintenta.
    for intento in range(1, 13):
        try:
            return psycopg2.connect(host=host, port=int(port), dbname=db, user=user, password=pwd,
                                    sslmode="require", connect_timeout=20), ref
        except psycopg2.OperationalError as e:
            if intento == 12:
                raise
            print(f"  intento {intento}: aún no conecta ({str(e).strip().splitlines()[0][:120]}); reintento en 20 s")
            time.sleep(20)

def correr_sql(cur, archivo):
    with open(os.path.join(RAIZ, "sql", archivo), encoding="utf-8") as f:
        cur.execute(f.read())
    print("  SQL aplicado:", archivo)

def copiar(cur, tabla, archivo):
    ruta = os.path.join(RAIZ, "datos", archivo)
    with open(ruta, encoding="utf-8", newline="") as f:
        cols = next(csv.reader(f))
        f.seek(0)
        cur.copy_expert(f'copy public.{tabla} ({", ".join(cols)}) from stdin with (format csv, header true)', f)
    with open(ruta, encoding="utf-8", newline="") as f:
        filas = list(csv.DictReader(f))
    return filas

def main():
    env = leer_env()
    url = env.get("SUPABASE_DB_URL", "")
    if not url:
        sys.exit("Falta SUPABASE_DB_URL en el archivo .env.")
    con, ref = conectar(url)
    cur = con.cursor()
    correr_sql(cur, "01_tablas.sql")
    pen = copiar(cur, "pensionados", "pensionados.csv")
    s2 = copiar(cur, "pensionados_sheet2", "pensionados_sheet2.csv")
    wa = copiar(cur, "whatsapp_verificacion", "whatsapp_verificacion.csv")
    correr_sql(cur, "02_resumenes.sql")

    # --- Verificación: lo que quedó en Supabase debe ser idéntico a los CSV ---
    errores = []
    def check(nombre, esperado, obtenido):
        ok = esperado == obtenido
        print(f"  {'OK ' if ok else 'ERROR'} {nombre}: esperado {esperado} | en Supabase {obtenido}")
        if not ok: errores.append(nombre)
    for tabla, filas in [("pensionados", pen), ("pensionados_sheet2", s2), ("whatsapp_verificacion", wa)]:
        cur.execute(f"select count(*) from public.{tabla}")
        check(f"filas {tabla}", len(filas), cur.fetchone()[0])
    cur.execute("select sum(neto_pagar), sum(importe_pen), count(distinct nss), count(curp) from public.pensionados")
    s_neto, s_imp, nss_u, curps = cur.fetchone()
    check("suma neto_pagar", sum(Decimal(r["neto_pagar"]) for r in pen if r["neto_pagar"]).quantize(Decimal("0.01")), s_neto)
    check("suma importe_pen", sum(Decimal(r["importe_pen"]) for r in pen if r["importe_pen"]).quantize(Decimal("0.01")), s_imp)
    check("NSS distintos", len({r["nss"] for r in pen}), nss_u)
    check("CURP no vacías", sum(1 for r in pen if r["curp"]), curps)
    cur.execute("select hoja, status, count(*) from public.whatsapp_verificacion group by 1,2 order by 1,2")
    esperado = {}
    for r in wa: esperado[(int(r["hoja"]), r["status"])] = esperado.get((int(r["hoja"]), r["status"]), 0) + 1
    check("WhatsApp por hoja y estatus", dict(sorted(esperado.items())), {(h, s): n for h, s, n in cur.fetchall()})
    cur.execute("select registros from public.resumen_general")
    check("resumen_general.registros", len(pen), cur.fetchone()[0])
    cur.execute("select sum(registros) from public.resumen_delegacion")
    check("suma resumen_delegacion", len(pen), int(cur.fetchone()[0]))

    # --- Verificación del candado: el público NO puede leer las tablas con datos personales ---
    for tabla in ["pensionados", "pensionados_sheet2", "whatsapp_verificacion"]:
        cur.execute("savepoint candado")
        try:
            cur.execute("set local role anon")
            cur.execute(f"select count(*) from public.{tabla}")
            n = cur.fetchone()[0]
            print(f"  ERROR candado {tabla}: el público pudo leer {n} filas"); errores.append("candado " + tabla)
        except psycopg2.Error:
            print(f"  OK  candado {tabla}: el público no tiene acceso")
        cur.execute("rollback to savepoint candado")
    cur.execute("savepoint pub")
    cur.execute("set local role anon")
    cur.execute("select count(*) from public.resumen_delegacion")
    n = cur.fetchone()[0]
    cur.execute("rollback to savepoint pub")
    check("el público sí lee resumen_delegacion (filas)", True, n > 0)

    if errores:
        con.rollback()
        sys.exit(f"Se encontraron {len(errores)} diferencias; NO se guardó nada en Supabase: {errores}")
    con.commit()
    print(f"\nListo. Datos guardados y verificados en Supabase. URL del proyecto: https://{ref}.supabase.co")
    con.close()

if __name__ == "__main__":
    main()
