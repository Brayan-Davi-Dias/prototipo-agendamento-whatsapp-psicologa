// Demo estática — tudo simulado no navegador, sem backend.
const HORARIOS = ["09:00", "10:00", "11:00", "13:00", "14:00", "15:00", "16:00", "17:00"];
const WHATSAPP_EXEMPLO = "5511999999999";
const PRECOS = {primeira: 150, retorno: 120};

function iso(d) { return d.toISOString().slice(0, 10); }
function diaUtil(offset) {
  const d = new Date();
  d.setDate(d.getDate() + offset);
  while (d.getDay() === 0 || d.getDay() === 6) d.setDate(d.getDate() + 1);
  return iso(d);
}

// Agenda simulada: 3 consultas hoje, 3 na semana (nomes claramente fictícios).
const agenda = [
  {data: diaUtil(0), hora: "09:00", paciente: "Ana Exemplo", tipo: "primeira", modalidade: "presencial", status: "confirmado"},
  {data: diaUtil(0), hora: "10:00", paciente: "Bruno Fictício", tipo: "retorno", modalidade: "online", status: "confirmado"},
  {data: diaUtil(0), hora: "14:00", paciente: "Carla Demonstração", tipo: "primeira", modalidade: "online", status: "pendente"},
  {data: diaUtil(1), hora: "11:00", paciente: "Diego Teste", tipo: "retorno", modalidade: "presencial", status: "confirmado"},
  {data: diaUtil(2), hora: "15:00", paciente: "Elisa Simulação", tipo: "primeira", modalidade: "presencial", status: "pendente"},
  {data: diaUtil(3), hora: "16:00", paciente: "Ana Exemplo", tipo: "retorno", modalidade: "online", status: "concluido"},
];

const tipoLabel = (t) => t === "primeira" ? "Primeira consulta" : "Retorno";
const dataBR = (d) => { const [a, m, dia] = d.split("-"); return `${dia}/${m}/${a}`; };

function renderAgenda() {
  document.getElementById("lista-agenda").innerHTML = agenda
    .slice().sort((a, b) => (a.data + a.hora).localeCompare(b.data + b.hora))
    .map((c, i) => `<tr><td>${dataBR(c.data)}</td><td>${c.hora}</td><td>${c.paciente}</td><td>${tipoLabel(c.tipo)}</td><td>${c.modalidade === "online" ? "Online" : "Presencial"}</td><td><span class="tag">${c.status}</span></td>
      <td><button class="btn btn-sm" onclick="mudarStatus(${i},'confirmado')">Confirmar</button>
      <button class="btn btn-sm" onclick="mudarStatus(${i},'concluido')">Concluir</button>
      <button class="btn btn-sm btn-perigo" onclick="mudarStatus(${i},'cancelado')">Cancelar</button></td></tr>`).join("");
}
function mudarStatus(i, status) { agenda[i].status = status; renderAgenda(); }

// Troca de abas
document.querySelectorAll(".nav-btn").forEach(b => b.addEventListener("click", () => {
  document.getElementById("aba-agendar").hidden = b.dataset.aba !== "agendar";
  document.getElementById("aba-agenda").hidden = b.dataset.aba !== "agenda";
  if (b.dataset.aba === "agenda") renderAgenda();
}));

// Agendamento simulado
let horaSelecionada = null;
const inputData = document.getElementById("data");
const boxHorarios = document.getElementById("horarios");
const msg = document.getElementById("msg");
inputData.min = iso(new Date());

inputData.addEventListener("change", () => {
  horaSelecionada = null;
  const data = inputData.value;
  if (!data) return;
  const dia = new Date(data + "T12:00:00");
  const ocupados = new Set(agenda.filter(c => c.data === data && (c.status === "pendente" || c.status === "confirmado")).map(c => c.hora));
  const livres = (dia.getDay() === 0 || dia.getDay() === 6) ? [] : HORARIOS.filter(h => !ocupados.has(h));
  if (!livres.length) {
    boxHorarios.innerHTML = '<p class="muted">Sem horários livres nesse dia (fim de semana ou agenda cheia). Escolha outra data.</p>';
    return;
  }
  boxHorarios.innerHTML = "";
  livres.forEach(h => {
    const b = document.createElement("button");
    b.type = "button"; b.textContent = h;
    b.onclick = () => {
      horaSelecionada = h;
      boxHorarios.querySelectorAll("button").forEach(x => x.classList.remove("selecionado"));
      b.classList.add("selecionado");
    };
    boxHorarios.appendChild(b);
  });
});

document.getElementById("form-agendar").addEventListener("submit", (e) => {
  e.preventDefault();
  msg.textContent = "";
  if (!horaSelecionada) { msg.textContent = "Escolha um horário livre."; return; }
  const nome = document.getElementById("nome").value.trim();
  const tipo = document.getElementById("tipo").value;
  const modalidade = document.getElementById("modalidade").value;
  const data = inputData.value;
  const valor = PRECOS[tipo];
  agenda.push({data, hora: horaSelecionada, paciente: nome, tipo, modalidade, status: "pendente"});
  const texto = `Olá, Dra. [Nome da psicóloga]! Sou ${nome} e gostaria de agendar uma consulta.\nTipo: ${tipoLabel(tipo)} (${modalidade === "online" ? "Online" : "Presencial"})\nData: ${dataBR(data)} às ${horaSelecionada} (50 min)\nAguardo a confirmação. Obrigado(a)!`;
  document.getElementById("resumo").textContent =
    `${nome} — ${tipoLabel(tipo)} (${modalidade}) em ${dataBR(data)} às ${horaSelecionada}. Valor de exemplo: R$ ${valor.toFixed(2)}.`;
  document.getElementById("link-wa").href = "https://wa.me/" + WHATSAPP_EXEMPLO + "?text=" + encodeURIComponent(texto);
  document.getElementById("confirmacao").hidden = false;
  document.getElementById("confirmacao").scrollIntoView({behavior: "smooth"});
  renderAgenda();
});

renderAgenda();
