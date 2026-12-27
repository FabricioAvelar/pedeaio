# PedeAió

Sistema de delivery em Django para pequenos negócios de alimentação, como alternativa às taxas e integrações de plataformas como iFood e Rappi. Projeto acadêmico do curso de Sistemas para Internet (IFRN).

## O que o sistema faz

| Perfil | O que consegue fazer |
|---|---|
| **Cliente** | Cadastro e login, recuperação de senha por e-mail, catálogo com busca e categorias, favoritos, carrinho, cupons, endereços, pedido com Pix, cartão ou dinheiro, acompanhamento do pedido e cancelamento enquanto ele está Pendente |
| **Administrador** (`is_staff`) | Gestão de produtos, categorias, cupons e estoque (sem recarregar a página), painel de pedidos com troca de status e controle de reembolso de Pix, painel de clientes (perfil, ativar/desativar, histórico), relatórios **SIG** (indicadores) e **SAD** (apoio à decisão) com exportação em CSV e PDF |
| **Entregador** | Vê entregas disponíveis, aceita e conclui entregas |

Há também uma **API REST** (JWT) com a mesma regra de negócio do site. Fora do escopo atual: nota fiscal e pagamento Pix real (hoje o código Pix é gerado, mas a confirmação do pagamento é manual).

## Tecnologias

Python 3.13 · Django 6.1 · Django REST Framework · SimpleJWT · drf-spectacular (Swagger) · SQLite (desenvolvimento) / PostgreSQL (produção) · WhiteNoise · Gunicorn + Uvicorn · ReportLab (PDF) · HTML e CSS puros com JavaScript simples.

## Estrutura

```
apps/
  api/        API REST (/api/v1/) e documentação em apps/api/docs/API.md
  core/       login, cadastro, recuperação de senha, páginas públicas, utilidades (paginação, exportação)
  produtos/   catálogo, categorias, estoque
  pedidos/    carrinho, pedido, pagamento, histórico de status, reembolso
  painel/     painel do administrador para pedidos
  entregas/   painel e fluxo do entregador
  cupons/  favoritos/  usuarios/   cupons, favoritos, contas, endereços e gestão de clientes
  sig/  sad/  relatórios para o administrador
pedeaio/settings/   base.py, dev.py e prod.py
```

## Rodando localmente

Pré-requisitos: Python 3.13 e Git.

```bash
git clone https://github.com/FabricioAvelar/pedeaio.git
cd pedeaio

python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env            # Windows: copy .env.example .env
```

No `.env`, para desenvolvimento, preencha pelo menos:

```
SECRET_KEY=<gere com: python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())">
DEBUG=True
ALLOWED_HOSTS=localhost,127.0.0.1
```

Depois:

```bash
export DJANGO_SETTINGS_MODULE=pedeaio.settings.dev   # Windows (PowerShell): $env:DJANGO_SETTINGS_MODULE="pedeaio.settings.dev"
python manage.py migrate
python manage.py createsuperuser    # o usuário exige e-mail, CPF e data de nascimento
python manage.py runserver
```

Acesse `http://127.0.0.1:8000/`. Em desenvolvimento o banco é um `db.sqlite3` local e os e-mails (como o de "Esqueci minha senha") aparecem **no terminal**, sem precisar de SMTP.

### Documentação da API

Com o servidor rodando: Swagger em `/api/docs/`, ReDoc em `/api/redoc/` e o guia completo em [`apps/api/docs/API.md`](apps/api/docs/API.md).

## Testes

O `manage.py test` sozinho não encontra os arquivos `test_*.py`; use a lista de módulos:

```bash
mods=$(find apps -name 'tests.py' -o -name 'test_*.py' | sed 's/\.py$//;s#/#.#g' | sort | tr '\n' ' ')
python manage.py test $mods --parallel 4
```

## Variáveis de ambiente

Nunca coloque valores reais no Git: use o `.env` (ignorado pelo Git) ou o painel do Render.

| Variável | Para que serve |
|---|---|
| `SECRET_KEY` | Chave secreta do Django (obrigatória) |
| `DEBUG` | `True` só em desenvolvimento |
| `DJANGO_SETTINGS_MODULE` | `pedeaio.settings.dev` ou `pedeaio.settings.prod` |
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | Domínios do site (em produção, o domínio do Render, com `https://` na segunda) |
| `DATABASE_URL` | Banco em produção (o Render preenche) |
| `ADMIN_URL` | Caminho do admin do Django (troque em produção) |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` | SMTP para recuperação de senha (ex.: Resend, `smtp.resend.com`, usuário `resend`, senha = API key). O remetente precisa ser de um domínio verificado no serviço |
| `S3_BUCKET_NAME`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `S3_ENDPOINT_URL`, `S3_REGION` | Armazenamento das imagens enviadas (opcional). Sem isso, no plano gratuito do Render as imagens enviadas se perdem a cada deploy |
| `WEB_CONCURRENCY` | Número de workers do Gunicorn (2 no plano gratuito, que tem pouca memória) |

## Deploy no Render

O arquivo [`render.yaml`](render.yaml) descreve o banco PostgreSQL e o serviço web; o [`build.sh`](build.sh) instala dependências, roda `collectstatic` e `migrate`.

1. No Render, crie um **Blueprint** apontando para o repositório.
2. Em *Environment*, preencha as variáveis marcadas como manuais (`ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `EMAIL_*`, `DEFAULT_FROM_EMAIL` e, se usar, `S3_*`).
3. Crie o primeiro administrador **na sua máquina**, apontando para o banco do Render (o plano gratuito não tem Shell): defina `DATABASE_URL` com a *External Database URL* e rode `python manage.py createsuperuser` com `DJANGO_SETTINGS_MODULE=pedeaio.settings.prod`.

Observações do plano gratuito: o banco PostgreSQL expira após cerca de 30 dias (recrie ou migre antes) e o serviço "dorme" após inatividade. Em produção o site força HTTPS e envia HSTS por 1 ano.

## Como contribuir

- Trabalho organizado em sprints (Scrum) no ClickUp; uma branch por tarefa e Pull Request para `main`.
- Views entregam um único dicionário `context` ao `render`.
- Comentários em CSS seguem o formato de uma linha em maiúsculas, por exemplo `/* AÇÕES DA BUSCA */`.
- Toda mudança de modelo precisa da migration no mesmo commit; rode os testes antes de abrir o PR.

## Equipe

Fabrício Avelar, Antônio Correia, Emilly e Juan, estudantes de Sistemas para Internet (IFRN).
