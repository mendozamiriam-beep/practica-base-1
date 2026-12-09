-- Paso 2b. Tablas de cifras resumidas: lo ÚNICO que la página de Vercel puede leer.
-- Ninguna trae CURP, NSS, nombres, teléfonos ni domicilios.
drop table if exists public.resumen_general, public.resumen_delegacion, public.resumen_tipo_pension,
  public.resumen_neto_rangos, public.resumen_whatsapp cascade;

create table public.resumen_general as
select
  max(anio) as anio, max(mes) as mes,
  count(*) as registros,
  count(distinct nss) as nss_unicos,
  count(*) filter (where sexo = 'MUJER') as mujeres,
  count(*) filter (where sexo = 'HOMBRE') as hombres,
  count(*) filter (where sexo is null or sexo not in ('MUJER', 'HOMBRE')) as sexo_sin_dato,
  count(*) filter (where ent_pen_des is null) as delegacion_sin_dato,
  round(avg(neto_pagar), 2) as neto_promedio,
  round(percentile_cont(0.25) within group (order by neto_pagar)::numeric, 2) as neto_p25,
  round(percentile_cont(0.50) within group (order by neto_pagar)::numeric, 2) as neto_mediana,
  round(percentile_cont(0.75) within group (order by neto_pagar)::numeric, 2) as neto_p75,
  percentile_cont(0.5) within group (order by tiempo_serv) as anios_serv_mediana,
  count(*) filter (where regexp_replace(coalesce(telefono, ''), '\s', '', 'g') ~ '^\d{10}$') as registros_tel_10_digitos,
  count(distinct regexp_replace(telefono, '\s', '', 'g'))
    filter (where regexp_replace(coalesce(telefono, ''), '\s', '', 'g') ~ '^\d{10}$') as telefonos_10_digitos_distintos
from public.pensionados;

create table public.resumen_delegacion as
with base as (
  select coalesce(ent_pen_des, 'SIN DATO') as delegacion, sexo, neto_pagar, tiempo_serv
  from public.pensionados
), nombres as (
  select delegacion,
    case
      when delegacion = 'SIN DATO' then 'Sin dato'
      when delegacion = 'OFICINAS CENTRALES' then 'Oficinas centrales'
      when delegacion = 'DELEGACION ESTATAL EN EL ESTADO DE MEXICO' then 'Estado de México'
      when delegacion like 'DELEGACION EN LA ZONA %' then
        'CDMX ' || lower(split_part(substr(delegacion, length('DELEGACION EN LA ZONA ') + 1), ' ', 1))
      else replace(replace(replace(replace(replace(
             initcap(regexp_replace(delegacion, '^DELEGACION ESTATAL EN ', '')),
             'Michoacan', 'Michoacán'), 'Queretaro', 'Querétaro'), 'Yucatan', 'Yucatán'),
             'Nuevo Leon', 'Nuevo León'), 'San Luis Potosi', 'San Luis Potosí')
    end as delegacion_corta
  from (select distinct delegacion from base) d
)
select b.delegacion, n.delegacion_corta,
  count(*) as registros,
  round(100.0 * count(*) / sum(count(*)) over (), 2) as pct_registros,
  round(100.0 * count(*) filter (where b.sexo = 'MUJER')
        / nullif(count(*) filter (where b.sexo in ('MUJER', 'HOMBRE')), 0), 1) as pct_mujeres,
  -- Montos solo para grupos de 10 o más registros (evita mostrar la pensión de una persona).
  case when count(*) >= 10 then round(percentile_cont(0.5) within group (order by b.neto_pagar)::numeric, 2) end as neto_mediana,
  case when count(*) >= 10 then percentile_cont(0.5) within group (order by b.tiempo_serv) end as anios_serv_mediana
from base b join nombres n using (delegacion)
group by b.delegacion, n.delegacion_corta;

create table public.resumen_tipo_pension as
select tip_pen_act_des as tipo,
  case tip_pen_act_des
    when 'JUBILACION' then 'Jubilación'
    when 'EDAD Y TIEMPO DE SERVICIOS' then 'Edad y tiempo de servicios'
    when 'INVALIDEZ' then 'Invalidez'
    when 'CESANTIA POR EDAD AVANZADA' then 'Cesantía en edad avanzada'
    when 'INVALIDEZ CUENTA INDIVIDUAL' then 'Invalidez (cuenta individual)'
    else coalesce(tip_pen_act_des, 'Sin dato') end as tipo_corto,
  count(*) as registros,
  round(100.0 * count(*) / sum(count(*)) over (), 2) as pct_registros,
  -- Montos solo para grupos de 10 o más registros (evita mostrar la pensión de una persona).
  case when count(*) >= 10 then round(percentile_cont(0.5) within group (order by neto_pagar)::numeric, 2) end as neto_mediana
from public.pensionados
group by tip_pen_act_des;

create table public.resumen_neto_rangos as
with r as (
  select least(floor(neto_pagar / 5000)::int, 7) as orden from public.pensionados where neto_pagar is not null
)
select orden,
  case when orden = 7 then '35 mil o más'
       else (orden * 5)::text || '–' || (orden * 5 + 5)::text || ' mil' end as rango,
  count(*) as registros,
  round(100.0 * count(*) / sum(count(*)) over (), 2) as pct_registros
from r group by orden;

create table public.resumen_whatsapp as
select hoja, status,
  case status when 'Available' then 'Con WhatsApp' when 'NotAvailable' then 'Sin WhatsApp' else 'Sin dato' end as estatus,
  count(*) as registros,
  round(100.0 * count(*) / sum(count(*)) over (partition by hoja), 2) as pct_hoja
from public.whatsapp_verificacion
group by hoja, status;

-- Permisos: el público (la página) solo puede LEER estas tablas de resumen.
do $$
declare t text;
begin
  foreach t in array array['resumen_general', 'resumen_delegacion', 'resumen_tipo_pension',
                           'resumen_neto_rangos', 'resumen_whatsapp'] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('revoke all on table public.%I from anon, authenticated', t);
    execute format('grant select on table public.%I to anon, authenticated', t);
    execute format('create policy "lectura publica de cifras resumidas" on public.%I for select to anon, authenticated using (true)', t);
  end loop;
end $$;
