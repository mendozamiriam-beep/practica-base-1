"""Paso 3. Escribe web/config.js con la dirección del proyecto de Supabase y la llave pública (publishable).
Ambos valores son públicos por diseño: la llave solo puede leer las tablas de resumen (ver sql/02_resumenes.sql).
Uso: python scripts/03_config_web.py
"""
import os, re, sys, json
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
env = {}
with open(os.path.join(RAIZ, ".env"), encoding="utf-8-sig") as f:
    for l in f:
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); env[k.strip()] = v.strip().strip('"').strip("'")
url, key = env.get("SUPABASE_DB_URL", ""), env.get("SUPABASE_PUBLISHABLE_KEY", "")
ref = env.get("SUPABASE_PROJECT_REF", "")
if not ref:
    m = re.match(r"^postgres(?:ql)?://postgres\.([a-z0-9]+):", url) or re.search(r"@db\.([a-z0-9]+)\.supabase\.co", url)
    if not m: sys.exit("No encontré el identificador del proyecto (SUPABASE_PROJECT_REF o SUPABASE_DB_URL).")
    ref = m.group(1)
if not (key.startswith("sb_publishable_") or key.startswith("eyJ")):
    sys.exit("SUPABASE_PUBLISHABLE_KEY debe ser la llave pública (sb_publishable_…). Nunca uses la secret/service_role aquí.")
if key.startswith("eyJ") and '"service_role"' in __import__("base64").urlsafe_b64decode(key.split(".")[1] + "==").decode("utf-8", "ignore"):
    sys.exit("Esa es la llave service_role (secreta). Usa la publishable/anon.")
cfg = {"url": f"https://{ref}.supabase.co", "key": key}
with open(os.path.join(RAIZ, "web", "config.js"), "w", encoding="utf-8") as f:
    f.write("// Generado por scripts/03_config_web.py. Valores públicos: la llave solo ve cifras resumidas (tablas resumen_* y la función tablero).\n")
    f.write("window.SUPABASE_CONFIG = " + json.dumps(cfg, indent=2) + ";\n")
print("web/config.js listo para", cfg["url"])
