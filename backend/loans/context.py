from django.conf import settings


def site(request):
    return {
        'storage_is_temporary': settings.STORAGE_IS_TEMPORARY,
        'debt_burden_limit': settings.DEBT_BURDEN_LIMIT,
    }
