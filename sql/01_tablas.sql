-- Paso 2a. Tablas con la base completa (PRIVADAS: solo se ven desde el panel de Supabase o con la contraseña).
-- Se borran y se vuelven a crear cada vez que se corre el cargador.
drop table if exists public.pensionados, public.pensionados_sheet2, public.whatsapp_verificacion cascade;

create table public.pensionados (
  id bigint generated always as identity primary key,
  fila_excel int not null,
  anio smallint, mes smallint, nss bigint, curp text, nombre text, paterno text, materno text,
  sexo text, telefono text, columna1 text,
  primer_ramo int, primera_fecha date, ult_ramo int, ult_fecha date,
  tiempo_serv_trab int, tiempo_serv int,
  ent_pen int, ent_pen_des text,
  tip_pen_org int, tip_pen_org_des text, porcentaje numeric(6,2),
  tip_pen_act int, tip_pen_act_des text,
  fecha_inidi date, alta_nomina date,
  ent_pago int, ent_pago_des text,
  importe_pen numeric(12,2), importe_msm int, neto_pagar numeric(12,2),
  calle text, tipo_de_via text, calle2 text, calle01 text, calle3 text, calle5 text, calle4 text,
  colonia text, numero text
);
comment on table public.pensionados is 'Hoja «pensionadosdirectos» de base nacional whatsapp.xlsx (corte 2025-03). Datos personales: tabla privada.';

create table public.pensionados_sheet2 (
  id bigint generated always as identity primary key,
  fila_excel int not null,
  anio smallint, mes smallint, nss bigint, curp text, nombre text, paterno text, materno text,
  sexo text, telefono text, columna1 text,
  primer_ramo int, primera_fecha date, ult_ramo int, ult_fecha date,
  tiempo_serv_trab int, tiempo_serv int,
  ent_pen int, ent_pen_des text,
  tip_pen_org int, tip_pen_org_des text, porcentaje numeric(6,2),
  tip_pen_act int, tip_pen_act_des text,
  fecha_inidi date, alta_nomina date,
  ent_pago int, ent_pago_des text,
  importe_pen numeric(12,2), importe_msm int, neto_pagar numeric(12,2)
);
comment on table public.pensionados_sheet2 is 'Hoja «Sheet2» (49 filas, todas repetidas en «pensionadosdirectos»). Tabla privada.';

create table public.whatsapp_verificacion (
  id bigint generated always as identity primary key,
  hoja smallint not null,
  fila_excel int not null,
  telefono text,
  status text
);
comment on table public.whatsapp_verificacion is 'Hojas «1» y «2»: teléfono y si tiene WhatsApp (Available / NotAvailable). Tabla privada.';

-- Candado: seguridad por filas encendida y SIN permisos para el público (anon) ni usuarios (authenticated).
alter table public.pensionados enable row level security;
alter table public.pensionados_sheet2 enable row level security;
alter table public.whatsapp_verificacion enable row level security;
revoke all on table public.pensionados, public.pensionados_sheet2, public.whatsapp_verificacion from anon, authenticated;
