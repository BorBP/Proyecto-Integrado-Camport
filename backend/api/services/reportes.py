import csv
import io
from datetime import datetime, time

from django.db import transaction
from django.db.models import (
    Avg,
    Count,
    DurationField,
    ExpressionWrapper,
    F,
    Max,
    Min,
    Q,
)
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime
from rest_framework.exceptions import ValidationError

from api.models import Alerta, Reporte, Telemetria

CSV_DANGEROUS_PREFIXES = ('=', '+', '-', '@', '\t', '\r')


def sanitize_csv_cell(value):
    """Neutraliza inyección de fórmulas en Excel/Calc prefijando comilla simple."""
    if value is None:
        return ''
    text = str(value)
    if text.startswith(CSV_DANGEROUS_PREFIXES):
        return f"'{text}"
    return text


def parse_date_bound(raw_value, *, is_end=False, field_name='fecha'):
    """Convierte fecha YYYY-MM-DD o ISO-8601 a datetime aware inclusivo en zona local."""
    if raw_value is None:
        return None
    raw = str(raw_value).strip()
    if not raw:
        return None

    tz = timezone.get_current_timezone()
    # Si llega solo fecha sin hora, el límite superior debe incluir todo ese día
    if 'T' not in raw and ' ' not in raw and ':' not in raw:
        try:
            parsed_d = parse_date(raw)
        except ValueError:
            parsed_d = None
        if parsed_d is None:
            raise ValidationError({field_name: 'Fecha inválida. Use formato YYYY-MM-DD o ISO-8601.'})
        bound_time = time.max if is_end else time.min
        return timezone.make_aware(datetime.combine(parsed_d, bound_time), tz)

    try:
        parsed_dt = parse_datetime(raw)
    except ValueError:
        parsed_dt = None
    if parsed_dt is None:
        raise ValidationError({field_name: 'Fecha inválida. Use formato YYYY-MM-DD o ISO-8601.'})
    if timezone.is_naive(parsed_dt):
        return timezone.make_aware(parsed_dt, tz)
    return parsed_dt


def resolver_alerta_con_reporte(*, alerta, usuario, observaciones='', alerta_usuario=None):
    """Resuelve alerta y crea su reporte de forma atómica e idempotente (preserva MTTR)."""
    now = timezone.now()
    with transaction.atomic():
        if alerta_usuario is not None and not alerta_usuario.leido:
            alerta_usuario.leido = True
            if alerta_usuario.fecha_lectura is None:
                alerta_usuario.fecha_lectura = now
            alerta_usuario.save(update_fields=['leido', 'fecha_lectura'])

        alerta_locked = Alerta.objects.select_for_update().get(pk=alerta.pk)
        if not alerta_locked.resuelta:
            alerta_locked.resuelta = True
            if alerta_locked.fecha_resolucion is None:
                alerta_locked.fecha_resolucion = now
            alerta_locked.save(update_fields=['resuelta', 'fecha_resolucion'])
        elif alerta_locked.fecha_resolucion is None:
            alerta_locked.fecha_resolucion = now
            alerta_locked.save(update_fields=['fecha_resolucion'])

        Reporte.objects.get_or_create(
            alerta=alerta_locked,
            defaults={
                'generado_por': usuario,
                'observaciones': observaciones or '',
            },
        )
    return alerta_locked


def construir_csv_reportes(reportes_qs, *, mark_exported=False):
    """Genera contenido CSV seguro en UTF-8 con BOM y marca exportados atómicamente si aplica."""
    reportes_list = list(
        reportes_qs.select_related('alerta', 'alerta__animal', 'generado_por')
    )

    output = io.StringIO()
    output.write('\ufeff')
    writer = csv.writer(output, delimiter=';', quoting=csv.QUOTE_MINIMAL)

    writer.writerow([
        'ID Reporte',
        'Collar ID',
        'Display ID',
        'Tipo Animal',
        'Tipo Alerta',
        'Mensaje',
        'Valor Registrado',
        'Fecha Alerta',
        'Fecha Resolución',
        'Fecha Generación',
        'Generado Por',
        'Observaciones',
        'Exportado',
    ])

    for reporte in reportes_list:
        alerta = reporte.alerta
        animal = alerta.animal
        valor = alerta.valor_registrado if alerta.valor_registrado is not None else ''
        writer.writerow([
            sanitize_csv_cell(reporte.id),
            sanitize_csv_cell(animal.collar_id),
            sanitize_csv_cell(animal.display_id or ''),
            sanitize_csv_cell(animal.tipo_animal),
            sanitize_csv_cell(alerta.tipo_alerta),
            sanitize_csv_cell(alerta.mensaje),
            sanitize_csv_cell(valor),
            alerta.timestamp.strftime('%Y-%m-%d %H:%M:%S'),
            alerta.fecha_resolucion.strftime('%Y-%m-%d %H:%M:%S') if alerta.fecha_resolucion else '',
            reporte.fecha_generacion.strftime('%Y-%m-%d %H:%M:%S'),
            sanitize_csv_cell(reporte.generado_por.username if reporte.generado_por else ''),
            sanitize_csv_cell(reporte.observaciones or ''),
            'Sí' if reporte.exportado else 'No',
        ])

    if mark_exported and reportes_list:
        exported_ids = [reporte.id for reporte in reportes_list]
        with transaction.atomic():
            Reporte.objects.filter(id__in=exported_ids).update(
                exportado=True,
                fecha_exportacion=timezone.now(),
            )

    return output.getvalue()


def calcular_estadisticas_reportes(*, fecha_inicio=None, fecha_fin=None):
    """Calcula KPIs de alertas, MTTR y telemetría por especie mediante agregaciones SQL."""
    inicio_dt = parse_date_bound(fecha_inicio, is_end=False, field_name='fecha_inicio')
    fin_dt = parse_date_bound(fecha_fin, is_end=True, field_name='fecha_fin')

    alertas_qs = Alerta.objects.all()
    telemetria_qs = Telemetria.objects.all()

    if inicio_dt is not None:
        alertas_qs = alertas_qs.filter(timestamp__gte=inicio_dt)
        telemetria_qs = telemetria_qs.filter(timestamp__gte=inicio_dt)
    if fin_dt is not None:
        alertas_qs = alertas_qs.filter(timestamp__lte=fin_dt)
        telemetria_qs = telemetria_qs.filter(timestamp__lte=fin_dt)

    resumen = alertas_qs.aggregate(
        total=Count('id'),
        activas=Count('id', filter=Q(resuelta=False)),
        resueltas=Count('id', filter=Q(resuelta=True)),
        mttr=Avg(
            ExpressionWrapper(
                F('fecha_resolucion') - F('timestamp'),
                output_field=DurationField(),
            ),
            filter=Q(resuelta=True, fecha_resolucion__isnull=False),
        ),
    )

    total = resumen['total'] or 0
    activas = resumen['activas'] or 0
    resueltas = resumen['resueltas'] or 0
    mttr_delta = resumen['mttr']

    por_tipo = list(
        alertas_qs.values('tipo_alerta')
        .annotate(
            total=Count('id'),
            activas=Count('id', filter=Q(resuelta=False)),
            resueltas=Count('id', filter=Q(resuelta=True)),
        )
        .order_by('-total', 'tipo_alerta')
    )

    por_animal = [
        {
            'collar_id': row['animal__collar_id'],
            'display_id': row['animal__display_id'],
            'tipo_animal': row['animal__tipo_animal'],
            'total': row['total'],
            'activas': row['activas'],
            'resueltas': row['resueltas'],
        }
        for row in alertas_qs.values(
            'animal__collar_id',
            'animal__display_id',
            'animal__tipo_animal',
        )
        .annotate(
            total=Count('id'),
            activas=Count('id', filter=Q(resuelta=False)),
            resueltas=Count('id', filter=Q(resuelta=True)),
        )
        .order_by('-total', 'animal__collar_id')
    ]

    telemetria_por_especie = [
        {
            'especie': row['animal__tipo_animal'],
            'reading_count': row['reading_count'],
            'avg_temp': round(row['avg_temp'], 2) if row['avg_temp'] is not None else None,
            'min_temp': round(row['min_temp'], 2) if row['min_temp'] is not None else None,
            'max_temp': round(row['max_temp'], 2) if row['max_temp'] is not None else None,
            'avg_bpm': round(row['avg_bpm'], 2) if row['avg_bpm'] is not None else None,
            'min_bpm': row['min_bpm'],
            'max_bpm': row['max_bpm'],
        }
        for row in telemetria_qs.values('animal__tipo_animal')
        .annotate(
            reading_count=Count('id'),
            avg_temp=Avg('temperatura_corporal'),
            min_temp=Min('temperatura_corporal'),
            max_temp=Max('temperatura_corporal'),
            avg_bpm=Avg('frecuencia_cardiaca'),
            min_bpm=Min('frecuencia_cardiaca'),
            max_bpm=Max('frecuencia_cardiaca'),
        )
        .order_by('animal__tipo_animal')
    ]

    return {
        'resumen_alertas': {
            'total': total,
            'activas': activas,
            'resueltas': resueltas,
            'resolution_rate': round(resueltas / total, 4) if total else 0.0,
            'mttr_seconds': round(mttr_delta.total_seconds(), 2) if mttr_delta is not None else None,
        },
        'por_tipo': por_tipo,
        'por_animal': por_animal,
        'telemetria_por_especie': telemetria_por_especie,
    }
