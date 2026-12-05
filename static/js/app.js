// Painel: login, resumo do dashboard, mudança de status e exclusão de paciente.
const formLogin = document.getElementById('form-login');
if (formLogin) {
  formLogin.addEventListener('submit', async (e) => {
    e.preventDefault();
    const r = await fetch('/api/login', {method: 'POST', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({id: document.getElementById('id').value, senha: document.getElementById('senha').value})});
    const j = await r.json();
    if (j.sucesso) location.href = j.redirect || '/dashboard';
    else document.getElementById('msg').textContent = j.mensagem || 'Erro ao entrar.';
  });
}

async function carregarResumo() {
  const r = await fetch('/api/dashboard/resumo');
  if (!r.ok) return;
  const j = await r.json();
  document.getElementById('m-hoje').textContent = j.metricas.consultas_hoje;
  document.getElementById('m-pacientes').textContent = j.metricas.total_pacientes;
  document.getElementById('m-mes').textContent = j.metricas.consultas_mes;
  document.getElementById('m-pendentes').textContent = j.metricas.consultas_pendentes;
  const tipo = (t) => t === 'primeira' ? 'Primeira consulta' : 'Retorno';
  document.getElementById('proximas').innerHTML = j.proximas.length
    ? j.proximas.map(c => `<tr><td>${c.data}</td><td>${c.hora}</td><td>${c.paciente}</td><td>${tipo(c.tipo)}</td><td>${c.modalidade === 'online' ? 'Online' : 'Presencial'}</td><td><span class="tag">${c.status}</span></td></tr>`).join('')
    : '<tr><td colspan="6">Nenhum agendamento futuro.</td></tr>';
}

async function mudarStatus(id, status) {
  const r = await fetch(`/api/consultas/${id}/status`, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({status})});
  if (r.ok) location.reload();
  else alert('Não foi possível mudar o status.');
}

async function excluirPaciente(id) {
  if (!confirm('Excluir este paciente? As consultas dele continuam no histórico.')) return;
  const r = await fetch(`/api/pacientes/${id}`, {method: 'DELETE'});
  if (r.ok) location.reload();
  else alert('Não foi possível excluir.');
}
