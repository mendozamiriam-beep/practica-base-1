# Práctica base 1 · Excel → Supabase → Vercel

Práctica de TESEO Data Lab: subir una base de Excel a **Supabase** (base de datos en la nube) y
mostrar un **tablero interactivo** en **Vercel** (página web) que lee los datos en vivo.

**Tablero:** https://practica-base-1.vercel.app — filtros por delegación, tipo de pensión y sexo
(también con clic en las barras); cada cambio recalcula las cifras en Supabase y queda en el enlace
para compartir esa vista.

## Qué hay aquí

| Carpeta / archivo | Qué hace |
|---|---|
| `scripts/00_crear_proyecto_supabase.py` | Crea el proyecto en Supabase con tu llave personal y llena el `.env` (contraseña, conexión y llave pública). |
| `scripts/01_excel_a_csv.py` | Convierte el Excel en CSV limpios (carpeta `datos/`, **no se sube a GitHub**) y **quita los datos que identifican a las personas**. |
| `sql/01_tablas.sql` | Crea las tablas de la base, sin datos que identifiquen a las personas. Son **privadas**: el público no puede leerlas. |
| `sql/02_resumenes.sql` | Crea tablas de **cifras resumidas** (por delegación, tipo de pensión, rango de pensión, WhatsApp). Es lo único que la página puede leer. |
| `sql/03_tablero.sql` | Función `tablero(delegación, tipo, sexo)` que la página llama con cada filtro. Solo devuelve cifras agregadas. |
| `scripts/02_cargar_supabase.py` | Sube los CSV a Supabase (conexión directa o por la API, sin contraseña), crea resúmenes y función, y **verifica** conteos, sumas, la función que no exista ninguna columna con datos personales y que la llave pública no pueda leer las tablas de la base. |
| `scripts/03_config_web.py` | Escribe `web/config.js` con la dirección de Supabase y la llave pública. |
| `web/` | La página del tablero que se publica en Vercel. |

## Privacidad

El Excel original contiene datos personales (CURP, NSS, nombres, teléfonos, una columna de usuario y domicilios).
Por eso:

- **Esos datos no se suben a Supabase.** El paso 1 los quita y deja solo dos marcas que no identifican a nadie:
  si el registro tenía teléfono de 10 dígitos (`telefono_10_digitos`) y si tenía domicilio (`tiene_domicilio`).
  De las hojas de WhatsApp solo se guarda la hoja, la fila y si el número tiene WhatsApp, no el número.
- El Excel y los CSV **nunca** se suben a este repositorio (`.gitignore`).
- En Supabase las tablas de la base tienen la seguridad por filas encendida y sin permisos para el público.
- La página solo lee totales por grupo. Si un grupo tiene menos de 10 registros, solo se muestra cuántos son:
  sin montos, medianas, rangos ni desgloses por sexo o delegación (por ejemplo, un tipo de pensión con 1 solo registro).
- Las contraseñas viven en el archivo `.env`, que tampoco se sube. Ver `.env.ejemplo`.

## Cómo correrlo

```bash
python scripts/00_crear_proyecto_supabase.py   # solo la primera vez
python scripts/01_excel_a_csv.py "ruta/al/base nacional whatsapp.xlsx" datos
python scripts/02_cargar_supabase.py           # --sin-carga: rehace resúmenes y función; --solo-verificar
python scripts/03_config_web.py
cd web && vercel deploy --prod
```
