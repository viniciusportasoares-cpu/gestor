# Gestor · sistema de gestão para pequenas empresas (demonstração)

Sistema web feito em Django para organizar o dia a dia de uma empresa que atende clientes: cadastro e mapa de clientes, agenda das equipes, ordens de serviço, mensalidades, contas a pagar, funcionários e folha. Serve para prestadoras de serviço, comércios, restaurantes e outros negócios.

> **Esta é a versão de demonstração.** Todos os nomes, endereços, documentos, telefones e valores são **fictícios**, criados pelo comando `criar_demo`. Nenhum dado de cliente ou funcionário real está neste repositório.

## O que o sistema faz

| Área | O que tem |
|---|---|
| Início | Os números do mês, entradas × saídas dos últimos 6 meses, o que vence na semana, o que tem na agenda hoje e o que precisa de atenção |
| Clientes | Ficha de cada cliente com endereço, mensalidade, forma de pagamento e o histórico de atendimentos |
| Mapa | Onde estão os clientes, agrupados por região (as bolinhas se dividem ao aproximar), com o resumo por cidade e bairro |
| Agenda | Calendário do mês com os compromissos do comercial, do financeiro e da técnica, cada setor com a sua cor |
| Manutenções | Ordens de serviço (instalação, manutenção, preventiva, retirada, visita) com dia, técnico, situação e o que foi feito. A preventiva já agenda a próxima sozinha |
| Financeiro | Mensalidades por conta, recebimentos do mês, contas a pagar com fornecedores, contas fixas e parcelamentos |
| Funcionários | Cadastro, escalas 5x2 e 12x36 contadas pelo calendário, lançamentos do mês e planilha para o contador |
| Equipe e Histórico | Perfis de acesso e o registro de quem mudou o quê, e quando |

## Perfis de acesso

Cada pessoa vê só o que precisa para o seu trabalho:

| Perfil | Vê |
|---|---|
| Admin | Tudo, inclusive Equipe e Histórico |
| Comercial | Clientes, financeiro dos clientes, agenda e manutenções |
| Financeiro | O mesmo do Comercial, mais contas a pagar e o custo dos funcionários |
| RH | Funcionários, lançamentos e salários |
| Técnico | Agenda e ordens de serviço (sem CPF, e-mail, telefone ou valores do cliente) |
| Visitante | Tudo, menos Equipe e Histórico, para conhecer o sistema |

## Como rodar no seu computador

Precisa do [Python 3.13](https://www.python.org/downloads/) ou mais novo.

```bash
git clone https://github.com/SEU-USUARIO/gr-tatico-demo.git
cd gr-tatico-demo

python -m venv venv
# Windows (PowerShell):
venv\Scripts\Activate.ps1
# Mac ou Linux:
source venv/bin/activate

pip install -r requirements.txt
python manage.py makemigrations
python manage.py migrate
python manage.py criar_demo
python manage.py runserver
```

Abra <http://127.0.0.1:8000> e entre com um dos acessos:

| Usuário | Senha | Perfil |
|---|---|---|
| `visitante` | `visitante` | Visitante |
| `admin` | `demo-admin` | Admin |
| `comercial` | `demo-comercial` | Comercial |
| `financeiro` | `demo-financeiro` | Financeiro |
| `rh` | `demo-rh` | RH |
| `tecnico` | `demo-tecnico` | Técnico (Marcos) |
| `diego` | `demo-diego` | Técnico (Diego) |

Mexeu demais e quer voltar ao começo? `python manage.py criar_demo --zerar`

O mapa usa as imagens do OpenStreetMap, então precisa de internet.

## Tecnologias

- Python 3.13 e Django 6.1
- SQLite
- HTML, CSS e JavaScript sem framework
- Leaflet e Leaflet.markercluster (mapa), com imagens do OpenStreetMap
- openpyxl (planilha da folha)

## Cuidados com dados (LGPD)

- O sistema guarda só os dados necessários para contrato e cobrança. Não guarda dados bancários.
- Cada perfil vê apenas a sua parte; o técnico não vê documentos nem contatos do cliente.
- Toda alteração fica no histórico. Troca de senha é registrada, mas a senha nunca aparece.
- Para pôr os clientes no mapa, só o endereço vai para o serviço de localização, nunca nome, CPF ou telefone.

## Estrutura

```
config/                     configurações do Django (settings.py lê os segredos de variáveis de ambiente)
cadastro/
  models.py                 as tabelas do banco
  views.py, views_*.py      as telas (clientes, financeiro, contas a pagar, RH, agenda)
  agenda.py, painel.py ...  regras que as telas usam
  templates/cadastro/       o HTML das telas
  static/cadastro/          CSS, JavaScript e imagens
  management/commands/      comandos: criar_demo, criar_grupos
```

---

Projeto de Vinicius Porta Soares, estudante de Análise e Desenvolvimento de Sistemas, nascido das necessidades reais de uma empresa e pensado para servir a outros negócios.
