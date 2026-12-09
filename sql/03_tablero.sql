-- Paso 2c. Función del tablero interactivo: public.tablero(delegación, tipo de pensión, sexo).
-- La página la llama con la llave pública cada vez que cambia un filtro, y Supabase recalcula las cifras en vivo.
-- Devuelve SOLO cifras agregadas (conteos, medianas y rangos), nunca filas de personas.
-- Regla de privacidad: si un grupo tiene menos de 10 registros no se dan montos, medianas, distribución por rango
-- ni desgloses (sexo, delegación, tipo): solo cuántos registros tiene. Así nadie puede ver los rasgos de una persona.
-- Corre como su dueño (security definer) para poder leer las tablas privadas sin abrirlas al público.

create or replace function public.tablero(
  p_delegacion text default null,   -- valor de ent_pen_des (o 'SIN DATO'); null = todas
  p_tipo text default null,         -- valor de tip_pen_act_des; null = todos
  p_sexo text default null          -- 'MUJER', 'HOMBRE' o 'SIN DATO'; null = todos
)
returns jsonb
language sql
stable
security definer
set search_path = ''
as $$
with base as (
  select coalesce(p.ent_pen_des, 'SIN DATO') as delegacion,
         coalesce(p.tip_pen_act_des, 'SIN DATO') as tipo,
         case when p.sexo in ('MUJER', 'HOMBRE') then p.sexo else 'SIN DATO' end as sexo,
         p.neto_pagar, p.tiempo_serv, p.telefono_10_digitos
  from public.pensionados p
),
-- f: todos los filtros. fd: sin el filtro de delegación (para la gráfica de delegaciones). ft: sin el de tipo.
f  as (select * from base where (p_delegacion is null or delegacion = p_delegacion)
                            and (p_tipo is null or tipo = p_tipo) and (p_sexo is null or sexo = p_sexo)),
fd as (select * from base where (p_tipo is null or tipo = p_tipo) and (p_sexo is null or sexo = p_sexo)),
ft as (select * from base where (p_delegacion is null or delegacion = p_delegacion) and (p_sexo is null or sexo = p_sexo)),
n  as (select count(*) as n from f)
select jsonb_build_object(
  'filtros', jsonb_build_object('delegacion', p_delegacion, 'tipo', p_tipo, 'sexo', p_sexo),
  'minimo_montos', 10,
  'general', (
    select jsonb_build_object(
      'registros', count(*),
      'tel_10_digitos', case when count(*) >= 10 then count(*) filter (where telefono_10_digitos) end,
      'mujeres', case when count(*) >= 10 then count(*) filter (where sexo = 'MUJER') end,
      'hombres', case when count(*) >= 10 then count(*) filter (where sexo = 'HOMBRE') end,
      'sexo_sin_dato', case when count(*) >= 10 then count(*) filter (where sexo = 'SIN DATO') end,
      'neto_p25', case when count(*) >= 10 then round(percentile_cont(0.25) within group (order by neto_pagar)::numeric, 2) end,
      'neto_mediana', case when count(*) >= 10 then round(percentile_cont(0.50) within group (order by neto_pagar)::numeric, 2) end,
      'neto_p75', case when count(*) >= 10 then round(percentile_cont(0.75) within group (order by neto_pagar)::numeric, 2) end,
      'anios_serv_mediana', case when count(*) >= 10 then percentile_cont(0.5) within group (order by tiempo_serv) end)
    from f),
  -- Mediana del país con los demás filtros (sin el de delegación): línea de referencia de la gráfica de puntos.
  'neto_mediana_pais', (
    select case when count(*) >= 10 then round(percentile_cont(0.5) within group (order by neto_pagar)::numeric, 2) end from fd),
  'por_delegacion', (
    select case when (select count(*) from fd) < 10 then null
                else coalesce(jsonb_agg(to_jsonb(x) order by x.registros desc, x.delegacion_corta), '[]'::jsonb) end
    from (
      select d.delegacion, d.delegacion_corta, count(fd.delegacion) as registros,
             case when count(fd.delegacion) >= 10
                  then round(percentile_cont(0.5) within group (order by fd.neto_pagar)::numeric, 2) end as neto_mediana
      from public.resumen_delegacion d
      left join fd on fd.delegacion = d.delegacion
      group by d.delegacion, d.delegacion_corta
    ) x),
  'por_tipo', (
    select case when (select count(*) from ft) < 10 then null
                else coalesce(jsonb_agg(to_jsonb(x) order by x.registros desc, x.tipo_corto), '[]'::jsonb) end
    from (
      select t.tipo, t.tipo_corto, count(ft.tipo) as registros,
             case when count(ft.tipo) >= 10
                  then round(percentile_cont(0.5) within group (order by ft.neto_pagar)::numeric, 2) end as neto_mediana
      from public.resumen_tipo_pension t
      left join ft on ft.tipo = t.tipo
      group by t.tipo, t.tipo_corto
    ) x),
  'por_rango', (
    select case when (select n from n) < 10 then null else coalesce(jsonb_agg(to_jsonb(x) order by x.orden), '[]'::jsonb) end
    from (
      select g.orden,
             case when g.orden = 7 then '35 mil o más'
                  else (g.orden * 5)::text || '–' || (g.orden * 5 + 5)::text || ' mil' end as rango,
             count(f.neto_pagar) as registros
      from generate_series(0, 7) as g(orden)
      left join f on least(floor(f.neto_pagar / 5000)::int, 7) = g.orden
      group by g.orden
    ) x),
  'whatsapp', (
    select coalesce(jsonb_agg(to_jsonb(w) order by w.hoja, w.status), '[]'::jsonb) from public.resumen_whatsapp w)
);
$$;

comment on function public.tablero(text, text, text) is
  'Cifras agregadas para el tablero de Vercel. Sin filas de personas; montos, rangos y desgloses solo para grupos de 10 o más registros.';

revoke all on function public.tablero(text, text, text) from public;
grant execute on function public.tablero(text, text, text) to anon, authenticated;
