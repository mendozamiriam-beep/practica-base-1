"""Paso 1. Convierte el Excel «base nacional whatsapp.xlsx» en CSV limpios (carpeta datos/).
No cambia ningún valor: solo pone nombres de columna sin espacios, fechas en formato AAAA-MM-DD
y agrega la fila de Excel de origen para poder rastrear cada registro.
Uso: python scripts/01_excel_a_csv.py "C:/Users/mendo/Downloads/base nacional whatsapp.xlsx" datos
"""
import sys, os, datetime as dt, warnings
import pandas as pd
warnings.filterwarnings("ignore")

xlsx, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
hojas = pd.read_excel(xlsx, sheet_name=None, dtype=object)

RENOMBRE = {"Curp": "curp", "Columna1": "columna1", "CALLE": "calle", "tipo de via": "tipo_de_via",
            "CALLE2": "calle2", "CALLE3": "calle3", "CALLE4": "calle4"}
ENTEROS = ["anio", "mes", "nss", "primer_ramo", "ult_ramo", "tiempo_serv_trab", "tiempo_serv", "ent_pen",
           "tip_pen_org", "tip_pen_act", "ent_pago", "importe_msm"]
DECIMALES = ["porcentaje", "importe_pen", "neto_pagar"]
FECHAS = ["primera_fecha", "ult_fecha", "fecha_inidi", "alta_nomina"]

def texto(v):
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, (dt.datetime, pd.Timestamp)):
        return v.strftime("%Y-%m-%d")
    return str(v).strip()

def limpiar_pensionados(df):
    df = df.rename(columns=RENOMBRE).copy()
    df.insert(0, "fila_excel", range(2, len(df) + 2))
    for c in df.columns:
        if c == "fila_excel":
            continue
        if c in ENTEROS:
            df[c] = pd.to_numeric(df[c], errors="raise").astype("Int64")
        elif c in DECIMALES:
            df[c] = pd.to_numeric(df[c], errors="raise")
        elif c in FECHAS:
            df[c] = pd.to_datetime(df[c], errors="raise").dt.strftime("%Y-%m-%d")
        else:
            df[c] = df[c].map(texto)
    return df

pen = limpiar_pensionados(hojas["pensionadosdirectos"])
s2 = limpiar_pensionados(hojas["Sheet2"])
wa = []
for h in ["1", "2"]:
    d = hojas[h][["Telefono", "Status"]].dropna(how="all").copy()
    d.columns = ["telefono", "status"]
    d.insert(0, "fila_excel", d.index + 2)
    d.insert(0, "hoja", int(h))
    d["telefono"] = d["telefono"].map(texto)
    wa.append(d)
wa = pd.concat(wa, ignore_index=True)

pen.to_csv(os.path.join(out, "pensionados.csv"), index=False, encoding="utf-8")
s2.to_csv(os.path.join(out, "pensionados_sheet2.csv"), index=False, encoding="utf-8")
wa.to_csv(os.path.join(out, "whatsapp_verificacion.csv"), index=False, encoding="utf-8")

# Resumen de control (sin datos personales)
print("pensionados:", len(pen), "filas,", len(pen.columns), "columnas")
print("pensionados_sheet2:", len(s2), "filas")
print("whatsapp_verificacion:", len(wa), "filas;", wa.groupby(["hoja", "status"]).size().to_dict())
for h in [1, 2]:
    d = wa[wa.hoja == h]
    print(f"  hoja {h}, primeras 1000: Available =", (d.head(1000).status == "Available").sum(),
          "| todas:", (d.status == "Available").sum(), "de", len(d))
tel = pen["telefono"].fillna("").str.replace(" ", "", regex=False)
print("telefono longitudes (digitos):", tel.map(lambda t: len(t) if t.isdigit() else "no numérico").value_counts().to_dict())
print("telefonos repetidos (mismo número en >1 registro):", tel[tel.str.isdigit()].duplicated(keep=False).sum())
watel = wa["telefono"].fillna("").str.replace(" ", "", regex=False)
print("números de hojas 1-2 que aparecen en pensionados:", watel.isin(set(tel)).sum(), "de", len(wa))
print("neto_pagar cuantiles:", pen["neto_pagar"].quantile([0, .05, .25, .5, .75, .95, 1]).round(0).to_dict())
print("tiempo_serv cuantiles:", pen["tiempo_serv"].quantile([0, .25, .5, .75, 1]).to_dict())
