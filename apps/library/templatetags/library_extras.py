from django import template

register = template.Library()


@register.filter
def duration(seconds):
    """123.4 -> '2min' / 3725 -> '1h 2min'."""
    if not seconds:
        return ""
    seconds = int(seconds)
    hours, rem = divmod(seconds, 3600)
    minutes = rem // 60
    if hours:
        return f"{hours}h {minutes:02d}min"
    if minutes:
        return f"{minutes}min"
    return f"{seconds}s"


@register.filter
def timestamp(seconds):
    """Formato 01:02:03 para exibir o segundo da capa."""
    if seconds is None:
        return ""
    seconds = int(seconds)
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"
