"""Authenticated building overview and reporting views."""

from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone

from .broadcast_logs import export_json, filter_events, read_broadcast_logs
from .forms import BroadcastLogFilterForm, BuildingReportFilterForm
from .reporting import (
    REPORTS,
    csv_response,
    report_headers,
    report_queryset,
    report_rows,
)
from .services import building_dashboard
from apps.inventory.services.maintenance import schedule_state
from apps.notifications.services import notification_dashboard


@login_required
def dashboard(request):
    """Display the building-wide operational summary."""
    context = building_dashboard()
    context.update(notification_dashboard())
    return render(request, "management/dashboard.html", context)


def _display_filter_value(bound_field, value):
    """Return a human-readable value for a validated report filter."""
    if value is None or value == "":
        return ""

    field = bound_field.field

    # ModelChoiceField values are model instances, so their string
    # representation is the most useful display value.
    if hasattr(value, "_meta"):
        return str(value)

    # ChoiceField values should use their configured display labels.
    choices = dict(field.choices)
    return str(choices.get(value, value))


@login_required
def reports(request):
    """Show a validated, paginated report and export its same filtered dataset."""
    params = request.GET if request.GET else {"report": "inventory"}
    form = BuildingReportFilterForm(
        params, report=request.GET.get("report", "inventory")
    )
    valid = form.is_valid()
    report = form.cleaned_data.get("report", "inventory") if valid else "inventory"
    filters = form.cleaned_data if valid else {}
    queryset = report_queryset(report, filters)
    title = REPORTS[report][0]
    if request.GET.get("csv") == "1" and valid:
        objects = list(queryset)
        rows = report_rows(report, objects, filters)
        return csv_response(
            title, report_headers(report), [row["cells"] for row in rows]
        )

    # Derived schedule state is calculated from existing completions. Filter
    # before pagination for overdue inspection reports so counts/pages agree.
    if report == "overdue-inspections":
        queryset = [
            schedule
            for schedule in queryset
            if schedule_state(schedule)["state"] == "overdue"
        ]
    page = Paginator(queryset, 50).get_page(request.GET.get("page"))
    rows = report_rows(report, page.object_list, filters)
    applied_filters = [
        (
            form[name].label or name.replace("_", " ").title(),
            _display_filter_value(form[name], filters[name]),
        )
        for name in form.fields
        if name != "report" and filters.get(name)
    ]
    coverage = None
    if report == "assessment-coverage":
        total = queryset.count()
        assessed_count = (
            queryset.exclude(latest_status__isnull=True)
            .exclude(latest_status="unknown")
            .count()
        )
        coverage = {
            "total": total,
            "assessed": assessed_count,
            "unknown": queryset.filter(latest_status="unknown").count(),
            "not_assessed": queryset.filter(latest_status__isnull=True).count(),
            "percent": round(assessed_count * 100 / total) if total else 0,
        }
    query_params = request.GET.copy()
    query_params.pop("page", None)
    query_params.pop("csv", None)
    return render(
        request,
        "management/reports.html",
        {
            "form": form,
            "report": report,
            "report_title": title,
            "report_choices": REPORTS,
            "headers": report_headers(report),
            "rows": rows,
            "page": page,
            "result_count": page.paginator.count,
            "generated_at": timezone.now(),
            "applied_filters": applied_filters,
            "query_without_page": query_params.urlencode(),
            "coverage": coverage,
        },
    )


@login_required
def broadcast_logs(request):
    """Present recent Broadcast controller logs without changing their source."""
    data = read_broadcast_logs()
    components = sorted({
        (event['component_key'], event['component']) for event in data['events']
    }, key=lambda item: item[1].casefold())
    form = BroadcastLogFilterForm(
        request.GET or None,
        components=components,
        sessions=data['session_choices'],
        sources=data['sources'],
    )
    valid = form.is_valid()
    filters = form.cleaned_data if valid else {}
    events = filter_events(
        data['events'],
        {
            'q': filters.get('search'),
            'severity': filters.get('severity'),
            'component': filters.get('component'),
            'event_type': filters.get('event_type'),
            'start': filters.get('date_from'),
            'end': filters.get('date_to'),
            'session': filters.get('session'),
            'source': filters.get('source'),
            'quick': filters.get('quick'),
        },
        current_session=data['current_session'],
    )
    for index, event in enumerate(events):
        event['nearby_events'] = [
            other for other in events[max(0, index - 2):index + 3]
            if other['id'] != event['id']
            and other['session'] == event['session']
            and abs((other['timestamp'] - event['timestamp']).total_seconds()) <= 600
        ][:4]
    if request.GET.get('export') == 'json' and valid:
        response = HttpResponse(export_json(events), content_type='application/json; charset=utf-8')
        response['Content-Disposition'] = 'attachment; filename="broadcast-log-events.json"'
        return response

    counts = {
        'critical': sum(item['severity'] == 'critical' for item in data['events']),
        'errors': sum(item['severity'] == 'error' for item in data['events']),
        'warnings': sum(item['severity'] == 'warning' for item in data['events']),
        'total': len(data['events']),
    }
    distribution = []
    total = len(events)
    for label, severity, css_class in (
        ('Critical', 'critical', 'critical'),
        ('Errors', 'error', 'error'),
        ('Warnings', 'warning', 'warning'),
        ('Information', 'info', 'info'),
    ):
        count = sum(item['severity'] == severity for item in events)
        distribution.append((label, round(count * 100 / total) if total else 0, css_class))
    paginator = Paginator(events, 50)
    page = paginator.get_page(request.GET.get('page'))
    query_without_page = request.GET.copy()
    query_without_page.pop('page', None)
    query_without_page.pop('export', None)
    auto_refresh = request.GET.get('auto_refresh') == '1'
    return render(request, 'management/broadcast_logs.html', {
        **data,
        'form': form,
        'counts': counts,
        'distribution': distribution,
        'events': page,
        'page': page,
        'result_count': paginator.count,
        'query_without_page': query_without_page.urlencode(),
        'auto_refresh': auto_refresh,
        'generated_at': timezone.now(),
    })
