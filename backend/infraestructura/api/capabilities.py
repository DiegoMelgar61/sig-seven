"""Contrato de solo lectura para que la Web sepa si mostrar «Mantenimiento SIG».

No autoriza nada: el Admin vuelve a comprobar sesión y permisos en cada solicitud.
"""
from django.urls import reverse
from django.utils.cache import add_never_cache_headers, patch_vary_headers
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

APP = 'infraestructura'


class CapabilitiesView(APIView):
    # Solo la sesión de Django: sin Basic, para no provocar diálogos de credenciales en el navegador
    authentication_classes = [SessionAuthentication]
    permission_classes = [AllowAny]
    http_method_names = ['get', 'head', 'options']

    def get(self, request):
        user = request.user
        staff = user.is_authenticated and user.is_active and user.is_staff
        can_add = bool(staff and user.has_perm(f'{APP}.add_spatialelement'))
        can_change = bool(staff and user.has_perm(f'{APP}.change_spatialelement'))
        available = can_add or can_change
        response = Response({
            'authenticated': user.is_authenticated,
            'maintenance': {
                'available': available,
                'admin_url': reverse(f'admin:{APP}_spatialelement_changelist') if available else None,
                'can_add_element': can_add,
                'can_change_element': can_change,
            },
        })
        # Depende de la sesión: nunca se reutiliza desde una caché compartida
        add_never_cache_headers(response)
        patch_vary_headers(response, ('Cookie',))
        return response
