// Página pública: busca horários livres e agenda, gerando o link wa.me.
let horaSelecionada = null;
const inputData = document.getElementById('data');
const boxHorarios = document.getElementById('horarios');
const msg = document.getElementById('msg');

// Data mínima: hoje. Não deixa escolher fim de semana no calendário (validação extra no servidor).
inputData.min = new Date().toISOString().slice(0, 10);

inputData.addEventListener('change', async () => {
  horaSelecionada = null;
  const data = inputData.value;
  if (!data) return;
  const r = await fetch(`/api/horarios-livres?data=${data}`);
  const j = await r.json();
  if (!j.horarios.length) {
    boxHorarios.innerHTML = '<p class="muted">Sem horários livres nesse dia (fim de semana ou agenda cheia). Escolha outra data.</p>';
    return;
  }
  boxHorarios.innerHTML = '';
  j.horarios.forEach(h => {
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = h;
    b.onclick = () => {
      horaSelecionada = h;
      boxHorarios.querySelectorAll('button').forEach(x => x.classList.remove('selecionado'));
      b.classList.add('selecionado');
    };
    boxHorarios.appendChild(b);
  });
});

document.getElementById('form-agendar').addEventListener('submit', async (e) => {
  e.preventDefault();
  msg.textContent = '';
  if (!horaSelecionada) { msg.textContent = 'Escolha um horário livre.'; return; }
  const corpo = {
    nome: document.getElementById('nome').value.trim(),
    whatsapp: document.getElementById('whatsapp').value.trim(),
    email: document.getElementById('email').value.trim(),
    tipo: document.getElementById('tipo').value,
    modalidade: document.getElementById('modalidade').value,
    data: inputData.value, hora: horaSelecionada,
  };
  const r = await fetch('/api/agendar', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(corpo)});
  const j = await r.json();
  if (!r.ok) { msg.textContent = j.erro || 'Não foi possível agendar.'; return; }
  const [ano, mes, dia] = corpo.data.split('-');
  document.getElementById('resumo').textContent =
    `${corpo.nome} — ${corpo.tipo === 'primeira' ? 'Primeira consulta' : 'Retorno'} ` +
    `(${corpo.modalidade}) em ${dia}/${mes}/${ano} às ${corpo.hora}. Valor de exemplo: R$ ${j.valor.toFixed(2)}.`;
  document.getElementById('link-wa').href = j.wa_link;
  document.getElementById('confirmacao').hidden = false;
  document.getElementById('confirmacao').scrollIntoView({behavior: 'smooth'});
});
