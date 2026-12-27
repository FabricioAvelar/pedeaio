from django.urls import path
from .views import index, sair, login, register
from django.views.generic import TemplateView
from .senha import SolicitarRedefinicaoView, ConfirmarRedefinicaoView

urlpatterns = [
    path('',index,name='index'),
    path('logout/', sair, name='logout'),
    path('login/', login, name='login'),
    path('register/', register, name='register'),

    path('senha/esqueci/', SolicitarRedefinicaoView.as_view(), name='senha_esqueci'),
    path('senha/esqueci/enviado/', TemplateView.as_view(template_name='senha/enviado.html'), name='senha_esqueci_enviado'),
    path('senha/redefinir/<uidb64>/<token>/', ConfirmarRedefinicaoView.as_view(), name='senha_redefinir'),
    path('senha/redefinida/', TemplateView.as_view(template_name='senha/redefinida.html'), name='senha_redefinida'),
]