# Agendamento de Consultas de Psicologia via WhatsApp — protótipo (projeto fictício)

A paciente agenda sozinha pela página pública — escolhe o tipo de atendimento, a data e um horário livre — e o sistema gera o link do WhatsApp com a mensagem pronta para enviar à psicóloga. A psicóloga gerencia pacientes, agenda e confirmações no painel. Projeto de estudo / portfólio de Brayan Davi, estudante de ADS (Anhanguera).

> **Protótipo demonstrativo.** A psicóloga, os pacientes, as consultas e os valores são fictícios. Não use com dados reais sem preencher a configuração abaixo e revisar a segurança.

## ⚠️ Antes de mostrar a uma cliente real — preencher

- **Nome da psicóloga:** hoje está `Dra. [Nome da psicóloga]` (variável `PSICOLOGA_NOME`).
- **WhatsApp da psicóloga:** hoje está o número de exemplo claramente falso `5511999999999` (variável `PSICOLOGA_WHATSAPP`). É esse número que recebe o link `wa.me` — sem trocar, a mensagem iria para lugar nenhum.
- **Preços:** primeira consulta R$ 150,00 e retorno R$ 120,00 são **valores de exemplo** (`PRECO_PRIMEIRA_CONSULTA` / `PRECO_RETORNO`). Online e presencial têm o mesmo valor.
- **Senha:** troque a senha de demonstração (`PSICOLOGA_SENHA_ADMIN`).

## O que o sistema faz

- **Página pública de agendamento (sem login):** tipo (primeira consulta / retorno), modalidade (presencial / online), data e horário — só mostra horários livres. Cria a consulta como **pendente** e gera o link `wa.me` com a mensagem pronta (nome, tipo, data e hora).
- **Bloqueio de horário duplicado:** não permite dois agendamentos no mesmo dia e horário (nem pela página pública, nem pelo painel).
- **Horários de exemplo:** seg–sex, 9h, 10h, 11h, 13h, 14h, 15h, 16h e 17h, sessões de 50 min (duração configurável com `DURACAO_MINUTOS`). Fim de semana não atende.
- **Login da psicóloga (admin):** bloqueio após 5 tentativas erradas por 15 minutos, sessão de 8h, cookies HttpOnly.
- **Painel:** consultas de hoje, próximos agendamentos, total de pacientes e consultas do mês.
- **Pacientes:** cadastro com nome, WhatsApp, e-mail (opcional) e observações, com CRUD simples.
- **Agenda / Consultas:** a psicóloga confirma, cancela ou conclui cada consulta; status: pendente, confirmado, cancelado, concluído.
- **Logs** de acesso.

## Tecnologias

Python 3.12, Flask 3.1, SQLite, HTML/CSS/JavaScript (sem framework de front).

## Estrutura

```text
app.py              # Flask: config, banco, rotas e APIs (o app é servido a partir da RAIZ)
templates/          # agendar (pública), login, dashboard, agenda, consultas, pacientes, 403/404/500
static/css/         # style.css (escuro, responsivo)
static/js/          # app.js (painel), agendar.js (página pública)
requirements.txt    # dependências com versão fixa
Procfile            # web: gunicorn app:app
.env.example        # variáveis de ambiente (copie para .env)
docs/               # demo estática para GitHub Pages (só visual, sem backend)
```

O banco `database.db` é criado sozinho na primeira execução (`init_db()` roda na importação do app e no `__main__`). Ele não vai para o GitHub (está no `.gitignore`).

## Como rodar localmente

```bash
python -m venv .venv
source .venv/bin/activate        # no Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env             # opcional — preencha PSICOLOGA_NOME, PSICOLOGA_WHATSAPP e a senha
python app.py                    # abre em http://127.0.0.1:5000
```

Em produção (Render), configure `SECRET_KEY`, `PASSWORD_SALT` e as variáveis da psicóloga no painel e use `gunicorn app:app`. A rota `GET /health` responde `{"status": "ok"}` para o health check.

## Contas de demonstração

Senha pública e fictícia, só para testar localmente. Troque com `PSICOLOGA_SENHA_ADMIN`.

| Usuário | Senha | Quem é |
|---|---|---|
| admin | admin123 | Psicóloga (admin) |

## Fluxo (como funciona na prática)

1. A paciente abre a página inicial, escolhe **primeira consulta** ou **retorno**, **presencial** ou **online**, a data e um horário livre.
2. O sistema cria a consulta como **pendente** e mostra o botão **"Confirmar pelo WhatsApp"**, que abre o `wa.me` da psicóloga com a mensagem pronta.
3. A psicóloga recebe a mensagem, confere a agenda e **confirma** a consulta no painel (ou cancela, se o horário não servir).
4. Depois do atendimento, ela marca como **concluída**.

## Segurança — leia antes de expor

Este é um projeto de estudo, não um sistema de produção:

- As senhas são guardadas com **SHA-256 + salt**. Em produção o correto é **bcrypt ou argon2** com salt aleatório por senha.
- A conta de demonstração tem senha pública. Troque antes de expor o app (`PSICOLOGA_SENHA_ADMIN`).
- A `SECRET_KEY` vem de variável de ambiente; sem ela, o Flask gera uma aleatória a cada reinício (as sessões não sobrevivem ao restart).
- O bloqueio de login é guardado em memória — com vários workers do gunicorn, cada um tem o seu próprio contador. Em produção, use Redis ou o banco para isso.
- Os dados de exemplo são fictícios. Um sistema real de saúde precisa seguir a LGPD e as regras do CFP sobre prontuário e sigilo.
