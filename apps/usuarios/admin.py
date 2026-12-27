from django.contrib import admin
from .models import Usuario, HistoricoUsuario

@admin.register(Usuario)
class UsuarioAdmin(admin.ModelAdmin):
    list_display = ('email', 'first_name', 'is_staff', 'is_entregador')
    list_filter = ('is_staff', 'is_entregador')
    search_fields = ('email', 'first_name')
    list_editable = ('is_entregador',)

@admin.register(HistoricoUsuario)
class HistoricoUsuarioAdmin(admin.ModelAdmin):
    list_display = ('criado_em', 'autor_nome', 'alvo_nome', 'acao', 'de', 'para')
    list_filter = ('acao',)
    search_fields = ('autor_nome', 'alvo_nome')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
