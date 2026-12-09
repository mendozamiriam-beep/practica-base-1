"""Paso 1. Convierte el Excel «base nacional whatsapp.xlsx» en CSV limpios (carpeta datos/).
Pone nombres de columna sin espacios, fechas en formato AAAA-MM-DD y la fila de Excel de origen.
QUITA LOS DATOS QUE IDENTIFICAN A UNA PERSONA (CURP, NSS, nombre y apellidos, teléfono, Columna1 y domicilio):
no llegan a los CSV ni a Supabase. En su lugar quedan dos marcas que no identifican a nadie:
telefono_10_digitos (si el registro tenía un teléfono de 10 dígitos) y tiene_domicilio (si tenía algún dato de domicilio).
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

# Datos que identifican a una persona: se usan solo para calcular las marcas y luego se quitan.
SENSIBLES = ["nss", "curp", "nombre", "paterno", "materno", "telefono", "columna1"]
DOMICILIO = ["calle", "tipo_de_via", "calle2", "calle01", "calle3", "calle5", "calle4", "colonia", "numero"]

def quitar_sensibles(df):
    tel = df["telefono"].fillna("").astype(str).str.replace(r"\s", "", regex=True)
    df["telefono_10_digitos"] = tel.str.fullmatch(r"\d{10}")
    dom = [c for c in DOMICILIO if c in df.columns]
    if dom:
        df["tiene_domicilio"] = df[dom].notna().any(axis=1)
    return df.drop(columns=[c for c in SENSIBLES + DOMICILIO if c in df.columns])

pen0 = limpiar_pensionados(hojas["pensionadosdirectos"])
s20 = limpiar_pensionados(hojas["Sheet2"])
# Controles que necesitan los datos sensibles (solo cuentan; no se guardan)
nss_distintos, nss_repetidos = pen0["nss"].nunique(), int(pen0["nss"].duplicated(keep=False).sum())
tel0 = pen0["telefono"].fillna("").str.replace(" ", "", regex=False)
pen, s2 = quitar_sensibles(pen0), quitar_sensibles(s20)

wa = []
for h in ["1", "2"]:
    d = hojas[h][["Status"]].dropna(how="all").copy()   # el teléfono no se guarda: solo hoja, fila y estatus
    d.columns = ["status"]
    d.insert(0, "fila_excel", d.index + 2)
    d.insert(0, "hoja", int(h))
    wa.append(d)
wa = pd.concat(wa, ignore_index=True)

for df, nombre in [(pen, "pensionados"), (s2, "pensionados_sheet2"), (wa, "whatsapp_verificacion")]:
    quedan = [c for c in SENSIBLES + DOMICILIO if c in df.columns]
    assert not quedan, f"{nombre} aún trae columnas sensibles: {quedan}"
    df.to_csv(os.path.join(out, nombre + ".csv"), index=False, encoding="utf-8")

# Resumen de control (sin datos personales)
print("pensionados:", len(pen), "filas,", len(pen.columns), "columnas:", ", ".join(pen.columns))
print("pensionados_sheet2:", len(s2), "filas")
print("whatsapp_verificacion:", len(wa), "filas; columnas:", ", ".join(wa.columns), ";", wa.groupby(["hoja", "status"]).size().to_dict())
print("quitadas:", ", ".join(SENSIBLES + DOMICILIO))
print("NSS distintos:", nss_distintos, "| registros con NSS repetido:", nss_repetidos)
print("telefono_10_digitos:", int(pen["telefono_10_digitos"].sum()), "| tiene_domicilio:", int(pen["tiene_domicilio"].sum()))
print("teléfonos distintos (10 dígitos):", tel0[tel0.str.fullmatch(r"\d{10}")].nunique())
