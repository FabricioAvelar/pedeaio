from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import HistoricoUsuario

AJAX = {'HTTP_X_REQUESTED_WITH': 'XMLHttpRequest'}


def criar(email, cpf, nome='', **extra):
    return get_user_model().objects.create_user(
        username=email, email=email, password='senha-teste-123',
        cpf=cpf, nascimento=date(1990, 1, 1), first_name=nome, **extra,
    )


class PainelClientesTests(TestCase):
    def setUp(self):
        self.admin = criar('admin@example.com', '11111111111', 'Ana', is_staff=True)
        self.maria = criar('maria@example.com', '22222222222', 'Maria')
        self.jose = criar('jose@example.com', '33333333333', 'José', is_entregador=True)
        self.client.force_login(self.admin)

    # ----- acesso -----
    def test_cliente_comum_nao_acessa_o_painel(self):
        self.client.force_login(self.maria)
        for nome in ('clientes_gerenciar', 'clientes_historico'):
            resposta = self.client.get(reverse(nome))
            self.assertEqual(resposta.status_code, 302)   # vai para o login, não vê a lista

    def test_cliente_comum_nao_altera_ninguem(self):
        self.client.force_login(self.maria)
        self.client.post(reverse('cliente_alterar_perfil', args=[self.jose.ref_gestao]), {'perfil': 'admin'})
        self.client.post(reverse('cliente_alternar_ativo', args=[self.jose.ref_gestao]))
        self.jose.refresh_from_db()
        self.assertFalse(self.jose.is_staff)
        self.assertTrue(self.jose.is_active)
        self.assertEqual(HistoricoUsuario.objects.count(), 0)

    def test_alteracoes_exigem_post(self):
        resposta = self.client.get(reverse('cliente_alternar_ativo', args=[self.maria.ref_gestao]))
        self.assertEqual(resposta.status_code, 405)

    # ----- lista / busca / filtros -----
    def test_lista_mostra_todos_e_esconde_cpf_inteiro(self):
        resposta = self.client.get(reverse('clientes_gerenciar'))
        self.assertContains(resposta, 'maria@example.com')
        self.assertContains(resposta, '***.222.222-**')
        self.assertNotContains(resposta, '22222222222')

    def test_busca_por_nome_email_e_cpf(self):
        url = reverse('clientes_gerenciar')
        self.assertContains(self.client.get(url, {'q': 'mari'}), 'maria@example.com')
        self.assertNotContains(self.client.get(url, {'q': 'mari'}), 'jose@example.com')
        self.assertContains(self.client.get(url, {'q': 'jose@'}), 'jose@example.com')
        self.assertContains(self.client.get(url, {'q': '333.333.333-33'}), 'jose@example.com')
        self.assertNotContains(self.client.get(url, {'q': '333.333.333-33'}), 'maria@example.com')

    def test_filtro_por_perfil_e_status(self):
        url = reverse('clientes_gerenciar')
        r = self.client.get(url, {'perfil': 'entregador'})
        self.assertContains(r, 'jose@example.com')
        self.assertNotContains(r, 'maria@example.com')

        r = self.client.get(url, {'perfil': 'cliente'})
        self.assertContains(r, 'maria@example.com')
        self.assertNotContains(r, '<strong>Ana</strong>')

        r = self.client.get(url, {'perfil': 'admin'})
        self.assertContains(r, '<strong>Ana</strong>')
        self.assertNotContains(r, 'maria@example.com')

        self.maria.is_active = False
        self.maria.save()
        r = self.client.get(url, {'status': 'inativos'})
        self.assertContains(r, 'maria@example.com')
        self.assertNotContains(r, 'jose@example.com')

    def test_paginacao(self):
        for i in range(20):
            criar(f'extra{i}@example.com', f'9{i:010d}')
        r = self.client.get(reverse('clientes_gerenciar'))
        self.assertEqual(len(r.context['pagina']), 15)
        r = self.client.get(reverse('clientes_gerenciar'), {'page': 2})
        self.assertEqual(len(r.context['pagina']), 8)

    # ----- perfil -----
    def test_promove_para_entregador_e_registra_historico(self):
        url = reverse('cliente_alterar_perfil', args=[self.maria.ref_gestao])
        resposta = self.client.post(url, {'perfil': 'entregador'}, **AJAX)

        self.maria.refresh_from_db()
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta.json()['perfil'], 'entregador')
        self.assertTrue(self.maria.is_entregador)
        self.assertFalse(self.maria.is_staff)

        h = HistoricoUsuario.objects.get()
        self.assertEqual((h.autor, h.alvo, h.acao), (self.admin, self.maria, 'perfil'))
        self.assertEqual((h.de, h.para), ('Cliente', 'Entregador'))

    def test_promove_para_admin_e_volta_para_cliente(self):
        url = reverse('cliente_alterar_perfil', args=[self.jose.ref_gestao])
        self.client.post(url, {'perfil': 'admin'}, **AJAX)
        self.jose.refresh_from_db()
        self.assertTrue(self.jose.is_staff)
        self.assertFalse(self.jose.is_entregador)

        self.client.post(url, {'perfil': 'cliente'}, **AJAX)
        self.jose.refresh_from_db()
        self.assertFalse(self.jose.is_staff)
        self.assertFalse(self.jose.is_entregador)
        self.assertEqual(HistoricoUsuario.objects.count(), 2)

    def test_perfil_invalido_ou_igual_e_recusado_sem_historico(self):
        url = reverse('cliente_alterar_perfil', args=[self.maria.ref_gestao])
        self.assertEqual(self.client.post(url, {'perfil': 'dono'}, **AJAX).status_code, 400)
        self.assertEqual(self.client.post(url, {'perfil': 'cliente'}, **AJAX).status_code, 400)
        self.assertEqual(HistoricoUsuario.objects.count(), 0)

    def test_nao_altera_a_propria_conta(self):
        url = reverse('cliente_alterar_perfil', args=[self.admin.ref_gestao])
        r = self.client.post(url, {'perfil': 'cliente'}, **AJAX)
        self.admin.refresh_from_db()
        self.assertEqual(r.status_code, 400)
        self.assertTrue(self.admin.is_staff)

        r = self.client.post(reverse('cliente_alternar_ativo', args=[self.admin.ref_gestao]), **AJAX)
        self.admin.refresh_from_db()
        self.assertEqual(r.status_code, 400)
        self.assertTrue(self.admin.is_active)
        self.assertEqual(HistoricoUsuario.objects.count(), 0)

    def test_admin_comum_nao_mexe_em_superusuario(self):
        root = criar('root@example.com', '44444444444', 'Root', is_staff=True, is_superuser=True)
        r = self.client.post(reverse('cliente_alterar_perfil', args=[root.ref_gestao]), {'perfil': 'cliente'}, **AJAX)
        root.refresh_from_db()
        self.assertEqual(r.status_code, 400)
        self.assertTrue(root.is_staff)

    def test_referencia_invalida_da_404(self):
        for ref in ('00000000000', 'adulterada:abc:def'):
            r = self.client.post(reverse('cliente_alternar_ativo', args=[ref]), **AJAX)
            self.assertEqual(r.status_code, 404)

    def test_cpf_nao_aparece_nas_urls_do_painel(self):
        r = self.client.get(reverse('clientes_gerenciar'))
        self.assertNotContains(r, '/22222222222/')
        self.assertNotContains(r, '22222222222')

    def test_sem_javascript_redireciona_para_a_lista(self):
        url = reverse('cliente_alterar_perfil', args=[self.maria.ref_gestao])
        r = self.client.post(url, {'perfil': 'entregador', 'next': '/usuarios/clientes/?q=mar'}, follow=True)
        self.assertRedirects(r, '/usuarios/clientes/?q=mar')
        self.assertContains(r, 'agora é entregador')

    def test_next_externo_e_ignorado(self):
        url = reverse('cliente_alterar_perfil', args=[self.maria.ref_gestao])
        r = self.client.post(url, {'perfil': 'entregador', 'next': 'https://site-malicioso.com'})
        self.assertEqual(r.url, '/usuarios/clientes/')

    # ----- ativar / desativar -----
    def test_desativa_reativa_e_registra(self):
        url = reverse('cliente_alternar_ativo', args=[self.maria.ref_gestao])
        r = self.client.post(url, **AJAX)
        self.maria.refresh_from_db()
        self.assertFalse(r.json()['ativo'])
        self.assertFalse(self.maria.is_active)

        r = self.client.post(url, **AJAX)
        self.maria.refresh_from_db()
        self.assertTrue(r.json()['ativo'])
        self.assertTrue(self.maria.is_active)

        pares = list(HistoricoUsuario.objects.order_by('id').values_list('de', 'para'))
        self.assertEqual(pares, [('Ativa', 'Inativa'), ('Inativa', 'Ativa')])

    def test_conta_desativada_nao_entra_no_site_e_ve_aviso(self):
        self.client.post(reverse('cliente_alternar_ativo', args=[self.maria.ref_gestao]), **AJAX)
        self.client.logout()

        r = self.client.post(reverse('login'), {'email': 'maria@example.com', 'password': 'senha-teste-123'})
        self.assertContains(r, 'foi desativada')
        self.assertNotIn('_auth_user_id', self.client.session)

        r = self.client.post(reverse('login'), {'email': 'maria@example.com', 'password': 'errada'})
        self.assertContains(r, 'Usuário ou senha incorretos.')

    def test_conta_desativada_perde_a_sessao_aberta(self):
        outro = self.client_class()
        outro.force_login(self.maria)
        self.assertEqual(outro.get(reverse('meus_dados')).status_code, 200)

        self.client.post(reverse('cliente_alternar_ativo', args=[self.maria.ref_gestao]), **AJAX)
        self.assertEqual(outro.get(reverse('meus_dados')).status_code, 302)

    # ----- histórico -----
    def test_pagina_de_historico_e_filtro_por_conta(self):
        self.client.post(reverse('cliente_alterar_perfil', args=[self.maria.ref_gestao]), {'perfil': 'entregador'}, **AJAX)
        self.client.post(reverse('cliente_alternar_ativo', args=[self.jose.ref_gestao]), **AJAX)

        r = self.client.get(reverse('clientes_historico'))
        self.assertContains(r, 'Cliente')
        self.assertContains(r, 'Maria')
        self.assertContains(r, 'José')

        r = self.client.get(reverse('clientes_historico'), {'cliente': self.maria.ref_gestao})
        self.assertContains(r, 'Maria')
        self.assertNotContains(r, 'Inativa')

    def test_historico_sobrevive_a_exclusao_da_conta(self):
        self.client.post(reverse('cliente_alternar_ativo', args=[self.maria.ref_gestao]), **AJAX)
        self.maria.delete()
        h = HistoricoUsuario.objects.get()
        self.assertIsNone(h.alvo)
        self.assertEqual(h.alvo_nome, 'Maria')

    def test_sidebar_aponta_para_o_painel(self):
        r = self.client.get(reverse('dashboard'))
        self.assertContains(r, f'href="{reverse("clientes_gerenciar")}"')
