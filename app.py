"""
Agendamento de Consultas de Psicologia via WhatsApp — protótipo (projeto fictício / estudo)
Flask + SQLite. A paciente agenda sozinha pela página pública e confirma pelo WhatsApp;
a psicóloga gerencia tudo no painel (login admin).
"""
from __future__ import annotations

import hashlib
import logging
import os
import secrets
import sqlite3
import urllib.parse
from collections import defaultdict
from datetime import date, datetime, timedelta
from functools import wraps

from flask import Flask, g, jsonify, redirect, render_template, request, session, url_for

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("agendamento_psicologa")

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("FLASK_ENV") == "production",
    PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    DB_PATH=os.environ.get("DB_PATH", "database.db"),
    MAX_LOGIN_ATTEMPTS=5,
    LOCKOUT_MINUTES=15,
)

# --- Configuração da psicóloga (PLACEHOLDER — preencher antes de mostrar a uma cliente real) ---
PSICOLOGA_NOME = os.environ.get("PSICOLOGA_NOME", "Dra. [Nome da psicóloga]")
PSICOLOGA_WHATSAPP = os.environ.get("PSICOLOGA_WHATSAPP", "5511999999999")  # exemplo falso
DURACAO_MINUTOS = int(os.environ.get("DURACAO_MINUTOS", "50"))
PRECO_PRIMEIRA = float(os.environ.get("PRECO_PRIMEIRA_CONSULTA", "150"))
PRECO_RETORNO = float(os.environ.get("PRECO_RETORNO", "120"))

# Horários de exemplo: seg–sex, sessões de 50 min (configurável pela duração acima)
HORARIOS = ["09:00", "10:00", "11:00", "13:00", "14:00", "15:00", "16:00", "17:00"]
TIPOS = {"primeira": "Primeira consulta", "retorno": "Retorno"}
MODALIDADES = {"presencial": "Presencial", "online": "Online"}
STATUS_VALIDOS = {"pendente", "confirmado", "cancelado", "concluido"}

_login_attempts: dict[str, list[datetime]] = defaultdict(list)


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = sqlite3.connect(app.config["DB_PATH"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA journal_mode=WAL")
        g.db.execute("PRAGMA foreign_keys=ON")
    return g.db


@app.teardown_appcontext
def close_db(exc=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def hash_senha(senha: str) -> str:
    # Projeto de estudo: SHA-256 + salt. Em produção use bcrypt/argon2.
    salt = os.environ.get("PASSWORD_SALT", "psicologa_agendamento_salt_2026")
    return hashlib.sha256(f"{salt}{senha}".encode()).hexdigest()


def dict_row(row):
    return dict(row) if row else None


def dict_rows(rows):
    return [dict(r) for r in rows]


def sessao_expirada():
    ultimo = session.get("ultimo_acesso")
    if not ultimo:
        return True
    try:
        return datetime.utcnow() - datetime.fromisoformat(ultimo) > timedelta(hours=8)
    except (ValueError, TypeError):
        return True


def login_required(f):
    @wraps(f)
    def d(*a, **kw):
        if "usuario_id" not in session:
            return redirect(url_for("login_page")) if not request.is_json else (jsonify({"erro": "Não autenticado."}), 401)
        if sessao_expirada():
            session.clear()
            return redirect(url_for("login_page")) if not request.is_json else (jsonify({"erro": "Não autenticado."}), 401)
        session["ultimo_acesso"] = datetime.utcnow().isoformat()
        session.modified = True
        return f(*a, **kw)
    return d


def wa_link(nome: str, tipo: str, modalidade: str, data: str, hora: str) -> str:
    """Gera o link wa.me com a mensagem pronta para a psicóloga."""
    try:
        data_br = datetime.strptime(data, "%Y-%m-%d").strftime("%d/%m/%Y")
    except ValueError:
        data_br = data
    msg = (
        f"Olá, {PSICOLOGA_NOME}! Sou {nome} e gostaria de agendar uma consulta.\n"
        f"Tipo: {TIPOS.get(tipo, tipo)} ({MODALIDADES.get(modalidade, modalidade)})\n"
        f"Data: {data_br} às {hora} ({DURACAO_MINUTOS} min)\n"
        f"Aguardo a confirmação. Obrigado(a)!"
    )
    return "https://wa.me/" + PSICOLOGA_WHATSAPP + "?text=" + urllib.parse.quote(msg)


def horarios_livres(data: str) -> list[str]:
    """Horários livres de um dia (seg–sex). Fim de semana não atende."""
    try:
        d = datetime.strptime(data, "%Y-%m-%d").date()
    except ValueError:
        return []
    if d.weekday() >= 5:  # sábado e domingo
        return []
    ocupados = {
        r["hora"] for r in get_db().execute(
            "SELECT hora FROM consultas WHERE data=? AND status IN ('pendente','confirmado')", (data,)
        ).fetchall()
    }
    return [h for h in HORARIOS if h not in ocupados]


# ---------------------------------------------------------------- banco
def init_db() -> None:
    with app.app_context():
        db = get_db()
        db.executescript("""
        CREATE TABLE IF NOT EXISTS usuarios (
            id INTEGER PRIMARY KEY AUTOINCREMENT, usuario_id TEXT UNIQUE NOT NULL,
            senha_hash TEXT NOT NULL, nome TEXT, ativo INTEGER DEFAULT 1,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS pacientes (
            id INTEGER PRIMARY KEY AUTOINCREMENT, nome TEXT NOT NULL,
            whatsapp TEXT NOT NULL, email TEXT, observacoes TEXT,
            ativo INTEGER DEFAULT 1, criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS consultas (
            id INTEGER PRIMARY KEY AUTOINCREMENT, paciente_id INTEGER NOT NULL,
            data TEXT NOT NULL, hora TEXT NOT NULL, tipo TEXT DEFAULT 'primeira',
            modalidade TEXT DEFAULT 'presencial', status TEXT DEFAULT 'pendente',
            valor REAL DEFAULT 0, observacoes TEXT,
            criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY(paciente_id) REFERENCES pacientes(id));
        CREATE TABLE IF NOT EXISTS logs_acesso (
            id INTEGER PRIMARY KEY AUTOINCREMENT, usuario_id TEXT, ip TEXT,
            sucesso INTEGER, mensagem TEXT, criado_em TIMESTAMP DEFAULT CURRENT_TIMESTAMP);
        """)
        db.commit()
        _seed(db)


def _seed(db):
    if db.execute("SELECT COUNT(*) FROM usuarios").fetchone()[0] == 0:
        senha = os.environ.get("PSICOLOGA_SENHA_ADMIN", "admin123")
        if "PSICOLOGA_SENHA_ADMIN" not in os.environ:
            logger.warning("Usando senha de demonstração padrão (pública). Troque com PSICOLOGA_SENHA_ADMIN.")
        db.execute("INSERT INTO usuarios (usuario_id, senha_hash, nome) VALUES (?,?,?)",
                   ("admin", hash_senha(senha), PSICOLOGA_NOME))
    if db.execute("SELECT COUNT(*) FROM pacientes").fetchone()[0] == 0:
        # Nomes claramente fictícios, só para demonstração.
        db.executemany("INSERT INTO pacientes (nome, whatsapp, email, observacoes) VALUES (?,?,?,?)", [
            ("Ana Exemplo", "(11) 98800-0001", "ana.exemplo@email.com", "Paciente fictícia — primeira consulta."),
            ("Bruno Fictício", "(11) 98800-0002", "bruno.ficticio@email.com", "Paciente fictício — retorno."),
            ("Carla Demonstração", "(11) 98800-0003", "carla.demo@email.com", "Paciente fictícia — prefere online."),
            ("Diego Teste", "(11) 98800-0004", "diego.teste@email.com", "Paciente fictício."),
            ("Elisa Simulação", "(11) 98800-0005", "elisa.simulacao@email.com", "Paciente fictícia — prefere presencial."),
        ])
    if db.execute("SELECT COUNT(*) FROM consultas").fetchone()[0] == 0:
        hoje = date.today()
        # 6 consultas de exemplo: 3 hoje, 3 na semana (sempre em dia útil).
        def dia_util(offset: int) -> str:
            d = hoje + timedelta(days=offset)
            while d.weekday() >= 5:
                d += timedelta(days=1)
            return d.isoformat()

        db.executemany(
            "INSERT INTO consultas (paciente_id, data, hora, tipo, modalidade, status, valor, observacoes) "
            "VALUES (?,?,?,?,?,?,?,?)",
            [
                (1, dia_util(0), "09:00", "primeira", "presencial", "confirmado", PRECO_PRIMEIRA, "Exemplo — hoje."),
                (2, dia_util(0), "10:00", "retorno", "online", "confirmado", PRECO_RETORNO, "Exemplo — hoje."),
                (3, dia_util(0), "14:00", "primeira", "online", "pendente", PRECO_PRIMEIRA, "Exemplo — hoje, aguardando confirmação."),
                (4, dia_util(1), "11:00", "retorno", "presencial", "confirmado", PRECO_RETORNO, "Exemplo."),
                (5, dia_util(2), "15:00", "primeira", "presencial", "pendente", PRECO_PRIMEIRA, "Exemplo."),
                (1, dia_util(3), "16:00", "retorno", "online", "concluido", PRECO_RETORNO, "Exemplo — já realizada."),
            ],
        )
    db.commit()


# ---------------------------------------------------------------- erros
@app.errorhandler(403)
def e403(e):
    return (jsonify({"erro": "Acesso negado."}), 403) if request.is_json else (render_template("403.html"), 403)


@app.errorhandler(404)
def e404(e):
    return (jsonify({"erro": "Recurso não encontrado."}), 404) if request.is_json else (render_template("404.html"), 404)


@app.errorhandler(500)
def e500(e):
    logger.exception("Erro interno: %s", e)
    return (jsonify({"erro": "Erro interno do servidor."}), 500) if request.is_json else (render_template("500.html"), 500)


# ---------------------------------------------------------------- páginas
@app.route("/")
def index():
    """Página pública de agendamento (sem login)."""
    return render_template("agendar.html", psicologa=PSICOLOGA_NOME, whatsapp=PSICOLOGA_WHATSAPP,
                           duracao=DURACAO_MINUTOS, preco_primeira=PRECO_PRIMEIRA,
                           preco_retorno=PRECO_RETORNO, horarios=HORARIOS)


@app.route("/login")
def login_page():
    if "usuario_id" in session and not sessao_expirada():
        return redirect(url_for("dashboard"))
    return render_template("login.html", psicologa=PSICOLOGA_NOME)


@app.route("/dashboard")
@login_required
def dashboard():
    return render_template("dashboard.html", psicologa=PSICOLOGA_NOME)


@app.route("/pacientes")
@login_required
def pacientes_page():
    return render_template("pacientes.html", psicologa=PSICOLOGA_NOME,
                           pacientes=dict_rows(get_db().execute("SELECT * FROM pacientes ORDER BY nome").fetchall()))


@app.route("/agenda")
@login_required
def agenda_page():
    hoje = date.today().isoformat()
    rows = get_db().execute("""
        SELECT c.*, p.nome AS paciente, p.whatsapp FROM consultas c
        JOIN pacientes p ON p.id=c.paciente_id
        WHERE c.data>=? ORDER BY c.data, c.hora""", (hoje,)).fetchall()
    return render_template("agenda.html", psicologa=PSICOLOGA_NOME,
                           consultas=dict_rows(rows), hoje=hoje)


@app.route("/consultas")
@login_required
def consultas_page():
    rows = get_db().execute("""
        SELECT c.*, p.nome AS paciente, p.whatsapp FROM consultas c
        JOIN pacientes p ON p.id=c.paciente_id ORDER BY c.data DESC, c.hora""").fetchall()
    return render_template("consultas.html", psicologa=PSICOLOGA_NOME, consultas=dict_rows(rows))


# ---------------------------------------------------------------- API pública
@app.route("/api/horarios-livres")
def api_horarios_livres():
    data = request.args.get("data", "")
    if not data:
        return jsonify({"erro": "Informe a data (AAAA-MM-DD)."}), 400
    livres = horarios_livres(data)
    return jsonify({"data": data, "horarios": livres, "duracao_min": DURACAO_MINUTOS,
                    "atende": bool(livres)})


@app.route("/api/agendar", methods=["POST"])
def api_agendar():
    """Agendamento público: cria paciente (se novo) + consulta pendente e devolve o link wa.me."""
    d = request.get_json(silent=True) or {}
    nome = (d.get("nome") or "").strip()
    whatsapp = (d.get("whatsapp") or "").strip()
    data = (d.get("data") or "").strip()
    hora = (d.get("hora") or "").strip()
    tipo = d.get("tipo", "primeira")
    modalidade = d.get("modalidade", "presencial")
    if not nome or not whatsapp or not data or not hora:
        return jsonify({"erro": "Nome, WhatsApp, data e hora são obrigatórios."}), 400
    if tipo not in TIPOS or modalidade not in MODALIDADES:
        return jsonify({"erro": "Tipo ou modalidade inválidos."}), 400
    try:
        dia = datetime.strptime(data, "%Y-%m-%d").date()
    except ValueError:
        return jsonify({"erro": "Data inválida."}), 400
    if dia < date.today():
        return jsonify({"erro": "Não dá para agendar no passado. Escolha hoje ou depois."}), 400
    if dia.weekday() >= 5:
        return jsonify({"erro": "Não atendemos sábado e domingo. Escolha um dia de semana (seg–sex)."}), 400
    if hora not in HORARIOS:
        return jsonify({"erro": "Horário inválido."}), 400
    db = get_db()
    ocupado = db.execute(
        "SELECT id FROM consultas WHERE data=? AND hora=? AND status IN ('pendente','confirmado')",
        (data, hora)).fetchone()
    if ocupado:
        return jsonify({"erro": "Esse horário já está ocupado. Escolha outro horário livre."}), 409
    paciente = db.execute("SELECT * FROM pacientes WHERE whatsapp=?", (whatsapp,)).fetchone()
    if paciente:
        paciente_id = paciente["id"]
        db.execute("UPDATE pacientes SET nome=? WHERE id=?", (nome, paciente_id))
    else:
        cur = db.execute("INSERT INTO pacientes (nome, whatsapp, email, observacoes) VALUES (?,?,?,?)",
                         (nome, whatsapp, d.get("email") or "", "Agendado pela página pública."))
        paciente_id = cur.lastrowid
    valor = PRECO_PRIMEIRA if tipo == "primeira" else PRECO_RETORNO
    db.execute("INSERT INTO consultas (paciente_id, data, hora, tipo, modalidade, status, valor, observacoes) "
               "VALUES (?,?,?,?,?,'pendente',?,?)",
               (paciente_id, data, hora, tipo, modalidade, valor, "Agendado pela página pública (WhatsApp)."))
    db.commit()
    return jsonify({"sucesso": True, "mensagem": "Consulta criada como pendente. Confirme pelo WhatsApp.",
                    "wa_link": wa_link(nome, tipo, modalidade, data, hora),
                    "valor": valor}), 201


# ---------------------------------------------------------------- API auth
@app.route("/api/login", methods=["POST"])
def api_login():
    if "usuario_id" in session:
        return jsonify({"sucesso": False, "mensagem": "Já autenticado."}), 400
    dados = request.get_json(silent=True) or {}
    uid, senha, ip = dados.get("id", "").strip(), dados.get("senha", ""), request.remote_addr
    if not uid or not senha:
        return jsonify({"sucesso": False, "mensagem": "Preencha todos os campos."}), 400
    tent = [t for t in _login_attempts[ip] if t > datetime.utcnow() - timedelta(minutes=app.config["LOCKOUT_MINUTES"])]
    _login_attempts[ip] = tent
    if len(tent) >= app.config["MAX_LOGIN_ATTEMPTS"]:
        return jsonify({"sucesso": False, "mensagem": f"Muitas tentativas. Tente novamente em {app.config['LOCKOUT_MINUTES']} minutos."}), 429
    row = get_db().execute("SELECT * FROM usuarios WHERE usuario_id=? AND ativo=1", (uid,)).fetchone()
    u = dict_row(row)
    if u and u["senha_hash"] == hash_senha(senha):
        _login_attempts.pop(ip, None)
        session.clear()
        session.permanent = True
        session.update({"usuario_id": u["usuario_id"], "nome": u["nome"],
                        "ultimo_acesso": datetime.utcnow().isoformat()})
        get_db().execute("INSERT INTO logs_acesso (usuario_id, ip, sucesso, mensagem) VALUES (?,?,1,?)", (uid, ip, "Acesso concedido."))
        get_db().commit()
        return jsonify({"sucesso": True, "mensagem": "Acesso concedido. Bem-vinda!", "usuario": u["nome"], "redirect": "/dashboard"}), 200
    _login_attempts[ip].append(datetime.utcnow())
    get_db().execute("INSERT INTO logs_acesso (usuario_id, ip, sucesso, mensagem) VALUES (?,?,0,?)", (uid, ip, "Credenciais inválidas."))
    get_db().commit()
    return jsonify({"sucesso": False, "mensagem": "Credenciais inválidas. Tente novamente."}), 401


@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify({"sucesso": True, "redirect": "/"}), 200


@app.route("/api/sessao")
@login_required
def api_sessao():
    return jsonify({"usuario_id": session.get("usuario_id"), "nome": session.get("nome"),
                    "psicologa": PSICOLOGA_NOME})


# ---------------------------------------------------------------- API painel
@app.route("/api/dashboard/resumo")
@login_required
def api_dashboard_resumo():
    db = get_db()
    hoje = date.today().isoformat()
    metricas = {
        "consultas_hoje": db.execute("SELECT COUNT(*) FROM consultas WHERE data=?", (hoje,)).fetchone()[0],
        "total_pacientes": db.execute("SELECT COUNT(*) FROM pacientes WHERE ativo=1").fetchone()[0],
        "consultas_mes": db.execute("SELECT COUNT(*) FROM consultas WHERE strftime('%Y-%m', data)=strftime('%Y-%m','now')").fetchone()[0],
        "consultas_pendentes": db.execute("SELECT COUNT(*) FROM consultas WHERE status='pendente'").fetchone()[0],
    }
    proximas = db.execute("""
        SELECT c.*, p.nome AS paciente, p.whatsapp FROM consultas c
        JOIN pacientes p ON p.id=c.paciente_id
        WHERE c.data>=? ORDER BY c.data, c.hora LIMIT 8""", (hoje,)).fetchall()
    return jsonify({"metricas": metricas, "proximas": dict_rows(proximas)})


@app.route("/api/pacientes", methods=["GET"])
@login_required
def api_pacientes():
    return jsonify(dict_rows(get_db().execute("SELECT * FROM pacientes ORDER BY nome").fetchall()))


@app.route("/api/pacientes", methods=["POST"])
@login_required
def api_paciente_criar():
    d = request.get_json(silent=True) or {}
    if not d.get("nome") or not d.get("whatsapp"):
        return jsonify({"erro": "Nome e WhatsApp são obrigatórios."}), 400
    get_db().execute("INSERT INTO pacientes (nome, whatsapp, email, observacoes) VALUES (?,?,?,?)",
                     (d["nome"], d.get("whatsapp"), d.get("email", ""), d.get("observacoes", "")))
    get_db().commit()
    return jsonify({"sucesso": True}), 201


@app.route("/api/pacientes/<int:pid>", methods=["PUT"])
@login_required
def api_paciente_editar(pid):
    d = request.get_json(silent=True) or {}
    if not d.get("nome") or not d.get("whatsapp"):
        return jsonify({"erro": "Nome e WhatsApp são obrigatórios."}), 400
    get_db().execute("UPDATE pacientes SET nome=?, whatsapp=?, email=?, observacoes=? WHERE id=?",
                     (d["nome"], d.get("whatsapp"), d.get("email", ""), d.get("observacoes", ""), pid))
    get_db().commit()
    return jsonify({"sucesso": True})


@app.route("/api/pacientes/<int:pid>", methods=["DELETE"])
@login_required
def api_paciente_excluir(pid):
    get_db().execute("UPDATE pacientes SET ativo=0 WHERE id=?", (pid,))
    get_db().commit()
    return jsonify({"sucesso": True})


@app.route("/api/consultas", methods=["GET"])
@login_required
def api_consultas():
    rows = get_db().execute("""
        SELECT c.*, p.nome AS paciente, p.whatsapp FROM consultas c
        JOIN pacientes p ON p.id=c.paciente_id ORDER BY c.data, c.hora""").fetchall()
    return jsonify(dict_rows(rows))


@app.route("/api/consultas", methods=["POST"])
@login_required
def api_consulta_criar():
    d = request.get_json(silent=True) or {}
    if not all(d.get(c) for c in ["paciente_id", "data", "hora"]):
        return jsonify({"erro": "Paciente, data e hora são obrigatórios."}), 400
    if d.get("hora") not in HORARIOS:
        return jsonify({"erro": "Horário inválido."}), 400
    db = get_db()
    ocupado = db.execute(
        "SELECT id FROM consultas WHERE data=? AND hora=? AND status IN ('pendente','confirmado')",
        (d["data"], d["hora"])).fetchone()
    if ocupado:
        return jsonify({"erro": "Esse horário já está ocupado."}), 409
    tipo = d.get("tipo", "primeira")
    valor = PRECO_PRIMEIRA if tipo == "primeira" else PRECO_RETORNO
    db.execute("INSERT INTO consultas (paciente_id, data, hora, tipo, modalidade, status, valor, observacoes) "
               "VALUES (?,?,?,?,?,'pendente',?,?)",
               (d["paciente_id"], d["data"], d["hora"], tipo, d.get("modalidade", "presencial"),
                valor, d.get("observacoes", "")))
    db.commit()
    return jsonify({"sucesso": True}), 201


@app.route("/api/consultas/<int:cid>/status", methods=["PUT"])
@login_required
def api_consulta_status(cid):
    d = request.get_json(silent=True) or {}
    if d.get("status") not in STATUS_VALIDOS:
        return jsonify({"erro": "Status inválido."}), 400
    get_db().execute("UPDATE consultas SET status=? WHERE id=?", (d["status"], cid))
    get_db().commit()
    return jsonify({"sucesso": True})


@app.route("/health")
def health():
    return jsonify({"status": "ok", "servico": "agendamento-psicologa-whatsapp"})


init_db()

if __name__ == "__main__":
    init_db()
    app.run(debug=os.environ.get("FLASK_ENV") != "production", port=int(os.environ.get("PORT", 5000)))
