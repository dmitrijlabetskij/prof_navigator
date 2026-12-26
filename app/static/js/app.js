/**
 * Клиентское приложение «Профессиональный навигатор» (Свердловская область).
 * Реализует ролевые сценарии: Школьник, Профориентолог, Предприятие-партнер.
 */

// Глобальное состояние
const state = {
  currentRole: 'student',
  currentStudent: null,
  hypotheses: [],
  selectedHypothesis: null,
  activeRoadmap: null,
  schema: null,
  selectedInterests: new Set(),
  selectedKlimov: new Set(),
  feedbackSelectedRating: 5,
  counselorSelectedStudent: null
};

// Инициализация при загрузке страницы
document.addEventListener('DOMContentLoaded', async () => {
  await loadDiagnosticSchema();
  initRatingStars();
  restoreSession();
  document.getElementById('history').ontoggle = async event => {
    if (!event.target.open) return;
    const container = document.getElementById('older-routes');
    container.replaceChildren();
    const res = await fetch('/api/v1/roadmaps?student_id=' + encodeURIComponent(state.currentStudent.id));
    const { data } = await res.json();
    for (const route of data) {
      if (state.hypotheses.some(h => h.id === route.hypothesis_id)) continue;
      const button = document.createElement('button');
      button.className = 'btn btn-outline btn-sm';
      button.textContent = [route.profession_title, new Date(route.created_at).toLocaleString('ru-RU'), route.progress_percentage + '%'].join(' · ');
      button.onclick = () => loadRoadmap(route.hypothesis_id);
      container.append(button);
    }
    if (!container.childElementCount) container.textContent = 'Прошлых маршрутов пока нет.';
  };
});

// Переключение ролей (Школьник, Наставник, Партнёр)
function switchRole(role) {
  state.currentRole = role;
  document.querySelectorAll('.role-tab').forEach(t => t.classList.remove('active'));
  document.querySelectorAll('.role-section').forEach(s => s.style.display = 'none');

  if (role === 'student') {
    if (state.selectedHypothesis) loadRoadmap(state.selectedHypothesis.id, false);
    document.querySelectorAll('.role-tab')[0].classList.add('active');
    document.getElementById('role-student').style.display = 'block';
  } else if (role === 'counselor') {
    document.querySelectorAll('.role-tab')[1].classList.add('active');
    document.getElementById('role-counselor').style.display = 'block';
    loadCounselorData();
  } else if (role === 'partner') {
    document.querySelectorAll('.role-tab')[2].classList.add('active');
    document.getElementById('role-partner').style.display = 'block';
    loadPartnerData();
  }
}

// Загрузка схемы опросника с бэкенда
async function loadDiagnosticSchema() {
  try {
    const res = await fetch('/api/v1/diagnostic/schema');
    const json = await res.json();
    state.schema = json.data;
    renderChips();
    for (const type of state.schema.holland_types) {
      const input = document.createElement('input');
      input.type = 'checkbox';
      input.value = type.id;
      const label = document.createElement('label');
      label.append(input, ' ' + type.label);
      document.getElementById('holland-chips').append(label);
    }
  } catch (err) {
    console.error('Ошибка загрузки схемы:', err);
  }
}

// Отрисовка интерактивных чипов интересов и типов Климова
function renderChips() {
  if (!state.schema) return;

  const intContainer = document.getElementById('interests-chips');
  intContainer.innerHTML = '';
  state.schema.interests.forEach(item => {
    const chip = document.createElement('div');
    chip.className = 'chip';
    chip.textContent = item.label;
    chip.onclick = () => toggleInterest(chip, item.id);
    intContainer.appendChild(chip);
  });

  const klimovContainer = document.getElementById('klimov-chips');
  klimovContainer.innerHTML = '';
  state.schema.klimov_types.forEach(item => {
    const chip = document.createElement('div');
    chip.className = 'chip';
    chip.textContent = item.label;
    chip.onclick = () => toggleKlimov(chip, item.id);
    klimovContainer.appendChild(chip);
  });
}

function toggleInterest(element, id) {
  if (state.selectedInterests.has(id)) {
    state.selectedInterests.delete(id);
    element.classList.remove('selected');
  } else {
    state.selectedInterests.add(id);
    element.classList.add('selected');
  }
}

function toggleKlimov(element, id) {
  if (state.selectedKlimov.has(id)) {
    state.selectedKlimov.delete(id);
    element.classList.remove('selected');
  } else {
    state.selectedKlimov.add(id);
    element.classList.add('selected');
  }
}

// Заполнение демо-данными в 1 клик
function fillDemoStudent() {
  document.getElementById('diag-name').value = 'Даниил Попов';
  document.getElementById('diag-city').value = 'Екатеринбург';
  document.getElementById('diag-grade').value = '9';

  state.selectedInterests.clear();
  state.selectedKlimov.clear();

  ['программирование', 'математика', 'робототехника'].forEach(id => state.selectedInterests.add(id));
  ['знаковая система', 'техника'].forEach(id => state.selectedKlimov.add(id));

  // Обновляем визуальные классы чипов
  document.querySelectorAll('#interests-chips .chip').forEach(c => {
    c.classList.toggle('selected', ['Программирование и ИТ', 'Математика и аналитика данных', 'Робототехника и мехатроника'].includes(c.textContent));
  });
  document.querySelectorAll('#klimov-chips .chip').forEach(c => {
    c.classList.toggle('selected', c.textContent.includes('Знаковая система') || c.textContent.includes('Техника'));
  });
}

// Отправка формы диагностики и генерация 3–5 гипотез (Критерий 1)
async function handleDiagnosticSubmit(event) {
  event.preventDefault();

  const name = document.getElementById('diag-name').value.trim();
  const city = document.getElementById('diag-city').value;
  const grade = parseInt(document.getElementById('diag-grade').value, 10);

  const travel = document.getElementById('diag-travel').value;

  const payload = {
    student_name: name,
    city: city,
    grade: grade,
    selected_interests: Array.from(state.selectedInterests),
    klimov_preferences: Array.from(state.selectedKlimov),
    student_id: state.currentStudent?.id,
    holland_codes: Array.from(document.querySelectorAll('#holland-chips input:checked'), el => el.value),
    age: Number(document.getElementById('diag-age').value) || null,
    can_travel: travel ? travel === 'yes' : null,
    preferred_format: document.getElementById('diag-format').value,
    education_level: document.getElementById('diag-level').value
  };

  try {
    const res = await fetch('/api/v1/diagnostic/submit', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const json = await res.json();
    if (json.status !== 'success') {
      alert('Ошибка: ' + json.message);
      return;
    }

    state.currentStudent = json.data.student;
    state.hypotheses = json.data.hypotheses;
    state.selectedHypothesis = null;
    state.activeRoadmap = null;

    renderHypotheses();
  } catch (err) {
    alert('Сетевая ошибка при отправке: ' + err.message);
  }
}

// Сохранение сессии в localStorage
function saveSession() {
  if (state.currentStudent) {
    localStorage.setItem('prof_nav_student', JSON.stringify(state.currentStudent));
    localStorage.setItem('prof_nav_hypotheses', JSON.stringify(state.hypotheses));
    if (state.selectedHypothesis) {
      localStorage.setItem('prof_nav_selected_hyp', state.selectedHypothesis.id);
    }
  }
}

// Восстановление сессии при обновлении страницы
function restoreSession() {
  try {
    const savedStudent = localStorage.getItem('prof_nav_student');
    const savedHypotheses = localStorage.getItem('prof_nav_hypotheses');
    const savedSelectedHyp = localStorage.getItem('prof_nav_selected_hyp');

    if (savedStudent && savedHypotheses) {
      state.currentStudent = JSON.parse(savedStudent);
      state.hypotheses = JSON.parse(savedHypotheses);
      if (savedSelectedHyp) {
        state.selectedHypothesis = state.hypotheses.find(h => h.id === savedSelectedHyp) || state.hypotheses[0];
      } else if (state.hypotheses.length > 0) {
        state.selectedHypothesis = state.hypotheses[0];
      }
      renderHypotheses();

    }
  } catch (err) {
    console.error('Ошибка восстановления сессии:', err);
  }
}

function showToast(message) {
  const container = document.getElementById('toast-container');
  if (!container) return;
  const toast = document.createElement('div');
  toast.className = 'toast';
  toast.textContent = message;
  container.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateY(-10px)';
    toast.style.transition = 'all 0.3s ease';
    setTimeout(() => toast.remove(), 300);
  }, 2600);
}

function scrollToRoadmap() {
  const rmCard = document.getElementById('student-roadmap-card');
  if (rmCard) {
    rmCard.style.display = 'block';
    rmCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
}

function scrollToHypotheses() {
  const hypCard = document.getElementById('student-hypotheses-card');
  if (hypCard) {
    hypCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
  }
}

// Отрисовка карточек гипотез (Критерий 1)
function renderHypotheses() {
  document.getElementById('student-diagnostic-card').style.display = 'none';
  const hypCard = document.getElementById('student-hypotheses-card');
  hypCard.style.display = 'block';

  const list = document.getElementById('hypotheses-list');
  list.innerHTML = '';

  if (!state.selectedHypothesis && state.hypotheses.length > 0) {
    state.selectedHypothesis = state.hypotheses[0];
  }

  state.hypotheses.forEach((hyp, idx) => {
    const isSelected = state.selectedHypothesis && state.selectedHypothesis.id === hyp.id;
    const card = document.createElement('div');
    card.id = `hyp-card-${hyp.id}`;
    card.className = `hypothesis-card ${isSelected ? 'active-selected' : ''}`;
    
    // Метка статуса
    let statusLabel = 'Новая гипотеза';
    let statusColor = '#3b82f6';
    if (hyp.status === 'confirmed') {
      statusLabel = '✅ Подтверждена практикой';
      statusColor = '#10b981';
    } else if (hyp.status === 'rejected') {
      statusLabel = '❌ Опровергнута';
      statusColor = '#ef4444';
    } else if (hyp.status === 'doubted') {
      statusLabel = '❓ Требует доп. проб';
      statusColor = '#f59e0b';
    }

    card.innerHTML = `
      <div class="hyp-header">
        <div class="hyp-title">Гипотеза №${idx + 1}: ${hyp.profession_title}</div>
        <div class="match-badge">${hyp.match_score}% совпадение</div>
      </div>
      <div class="hyp-industry">Кластер: ${hyp.industry_name} • <span style="color: ${statusColor}; font-weight: 700;">${statusLabel}</span></div>
      <div class="hyp-explanation">${hyp.explanation}</div>
      <div style="margin-top: 10px;">
        <button class="btn ${isSelected ? 'btn-success' : 'btn-primary'} btn-sm" id="btn-hyp-${hyp.id}">
          ${isSelected ? '✓ Маршрут открыт (перейти ↓)' : '🚀 Открыть персональный маршрут'}
        </button>
      </div>
    `;

    const btn = card.querySelector(`#btn-hyp-${hyp.id}`);
    btn.onclick = (e) => {
      e.stopPropagation();
      if (state.selectedHypothesis && state.selectedHypothesis.id === hyp.id && state.activeRoadmap) {
        scrollToRoadmap();
      } else {
        handleOpenRoadmap(hyp.id, btn);
      }
    };

    card.onclick = () => {
      if (state.selectedHypothesis && state.selectedHypothesis.id === hyp.id && state.activeRoadmap) {
        scrollToRoadmap();
      } else {
        handleOpenRoadmap(hyp.id, btn);
      }
    };

    list.appendChild(card);
  });

  // Автоматически подготавливаем маршрут для первой гипотезы при первичном входе (без скролла)
  if (state.hypotheses.length > 0 && !state.activeRoadmap) {
    loadRoadmap(state.selectedHypothesis.id, false);
  }
}

async function handleOpenRoadmap(hypId, btn) {
  if (btn) {
    btn.disabled = true;
    btn.innerHTML = '⏳ Формируем маршрут...';
  }
  await loadRoadmap(hypId, true);
}

function updateHypothesesSelection(selectedHypId) {
  state.hypotheses.forEach(hyp => {
    const card = document.getElementById(`hyp-card-${hyp.id}`);
    const btn = document.getElementById(`btn-hyp-${hyp.id}`);
    const isSelected = (hyp.id === selectedHypId);

    if (card) {
      card.classList.toggle('active-selected', isSelected);
    }
    if (btn) {
      btn.disabled = false;
      if (isSelected) {
        btn.className = 'btn btn-success btn-sm';
        btn.innerHTML = '✓ Маршрут открыт (перейти ↓)';
        btn.onclick = (e) => {
          e.stopPropagation();
          scrollToRoadmap();
        };
      } else {
        btn.className = 'btn btn-primary btn-sm';
        btn.innerHTML = '🚀 Открыть персональный маршрут';
        btn.onclick = (e) => {
          e.stopPropagation();
          handleOpenRoadmap(hyp.id, btn);
        };
      }
    }
  });
}

function resetDiagnostic() {
  document.getElementById('history').open = false;

  document.getElementById('diag-name').value = state.currentStudent.name;
  document.getElementById('diag-city').value = state.currentStudent.city;
  document.getElementById('diag-grade').value = state.currentStudent.grade;
  state.hypotheses = [];
  state.selectedHypothesis = null;
  state.activeRoadmap = null;
  document.getElementById('student-diagnostic-card').style.display = 'block';
  document.getElementById('student-hypotheses-card').style.display = 'none';
  document.getElementById('student-roadmap-card').style.display = 'none';
  window.scrollTo({ top: 0, behavior: 'smooth' });
}

// Загрузка или генерация персонального маршрута (Критерий 2)
async function loadRoadmap(hypothesisId, shouldScroll = true) {
  if (!state.currentStudent) {
    const saved = localStorage.getItem('prof_nav_student');
    if (saved) {
      state.currentStudent = JSON.parse(saved);
    } else {
      alert('Данные школьника не найдены. Пожалуйста, пройдите экспресс-диагностику.');
      return;
    }
  }

  state.selectedHypothesis = state.hypotheses.find(h => h.id === hypothesisId) || { id: hypothesisId };

  try {
    const res = await fetch('/api/v1/roadmaps/generate', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        student_id: state.currentStudent.id,
        hypothesis_id: hypothesisId
      })
    });
    const json = await res.json();
    if (json.status !== 'success') {
      alert('Ошибка формирования маршрута: ' + json.message);
      return;
    }
    if (state.selectedHypothesis?.id !== hypothesisId) return;
    state.activeRoadmap = json.data;
    state.selectedHypothesis.profession_title = json.data.profession_title;
    saveSession();
    renderRoadmap();
    updateHypothesesSelection(hypothesisId);

    if (shouldScroll) {
      setTimeout(() => {
        scrollToRoadmap();
      }, 60);
      showToast(`📍 Маршрут открыт: ${state.selectedHypothesis ? state.selectedHypothesis.profession_title : ''}`);
    }
  } catch (err) {
    console.error('Ошибка маршрута:', err);
    alert('Не удалось загрузить маршрут: ' + err.message);
  }
}

// Отрисовка таймлайна персонального маршрута (Критерий 2)
function renderRoadmap() {
  const rm = state.activeRoadmap;
  if (!rm) return;

  const rmCard = document.getElementById('student-roadmap-card');
  rmCard.style.display = 'block';

  document.getElementById('roadmap-card-title').textContent = `📍 Маршрут: ${rm.profession_title}`;
  document.getElementById('roadmap-progress-badge').textContent = `Прогресс: ${rm.progress_percentage}%`;

  const timeline = document.getElementById('roadmap-timeline');
  timeline.innerHTML = '';

  rm.steps.forEach(step => {
    const isCompleted = step.status === 'completed';
    const isTrialStep = Boolean(step.trial_id);

    const stepEl = document.createElement('div');
    stepEl.className = `timeline-step ${isCompleted ? 'completed' : 'in-progress'}`;

    stepEl.innerHTML = `
      <div class="step-marker">
        <div class="step-circle">${isCompleted ? '✓' : step.stage_number}</div>
        <div class="step-line"></div>
      </div>
      <div class="step-content">
        <div class="step-title">${escapeHtml(step.title)}</div>
        <div class="step-desc">${escapeHtml(step.description)}</div>
        <div class="step-meta">
          <span class="badge badge-org">🏢 ${escapeHtml(step.organization_name || 'Самостоятельно')}</span>
          <span class="badge">📍 ${escapeHtml(step.organization_city || 'Город не указан')}</span>
          <span class="badge">Формат: ${escapeHtml(step.format)}</span>
          ${step.is_custom_by_counselor ? '<span class="badge badge-custom">🧑‍🏫 Добавлено наставником</span>' : ''}
        </div>
        ${step.counselor_note ? `<div style="font-size: 0.8rem; background: #fef9c3; padding: 6px 10px; border-radius: 6px; margin-bottom: 8px;"><strong>Заметка наставника:</strong> ${escapeHtml(step.counselor_note)}</div>` : ''}
        <div class="step-action-box"></div>
      </div>
    `;

    const details = stepEl.querySelector('.step-meta');
    if (step.due_date) details.append('Срок — ' + step.due_date);
    if (step.organization_address) details.append(step.organization_address);
    if (step.availability) details.append(step.availability);
    for (const [i, option] of step.options.entries()) {
      const info = document.createElement('div');
      info.className = 'opportunity';
      info.textContent = [
        i || isCompleted || (isTrialStep && step.trial_id !== option.id) ? 'Альтернатива' : 'Вариант',
        option.title, option.organization_name, option.organization_city, option.organization_address,
        option.format, option.level, option.available_slots?.join(', '),
        option.is_demo ? 'Демо' : option.partner_verified ? 'Подтверждено' : 'Без подтверждения',
        option.check.length ? 'Уточни у организатора — ' + option.check.join(', ') : ''
      ].filter(Boolean).join(' · ');
      if (/^https?:\/\//i.test(option.registration_url)) {
        const link = document.createElement('a');
        link.href = option.registration_url;
        link.textContent = ' Регистрация';
        info.append(link);
      }
      stepEl.querySelector('.step-action-box').before(info);
    }
    const actionBox = stepEl.querySelector('.step-action-box');
    if (!isCompleted) {
      if (isTrialStep) {
        const btn = document.createElement('button');
        btn.className = 'btn btn-success btn-sm';
        btn.innerHTML = '🎯 Пройти пробу и оставить отзыв';
        btn.onclick = () => openFeedbackModal(step.id, step.trial_id, step.title);
        actionBox.appendChild(btn);
      } else if (!step.availability || step.stage_number !== 2) {
        const btn = document.createElement('button');
        btn.className = 'btn btn-outline btn-sm';
        btn.innerHTML = '✓ Отметить выполнение';
        btn.onclick = () => completeGenericStep(step.id);
        actionBox.appendChild(btn);
      }
    } else {
      actionBox.innerHTML = `<span style="color: var(--success); font-weight: 700; font-size: 0.85rem;">✓ Выполнено</span>`;
    }

    for (const trial of step.previous_trials) {
      const review = document.createElement('button');
      review.className = 'btn btn-outline btn-sm';
      review.textContent = 'Уже участвовал? Оставить отзыв — ' + trial.title;
      review.onclick = () => openFeedbackModal(step.id, trial.id, trial.title);
      actionBox.append(review);
    }
    timeline.appendChild(stepEl);
  });
}

// Завершение обычного шага маршрута
async function completeGenericStep(stepId) {
  try {
    const res = await fetch(`/api/v1/roadmaps/steps/${stepId}/complete`, { method: 'POST' });
    const json = await res.json();
    if (json.status !== 'success') return alert(json.message);
    if (json.status === 'success') {
      await loadRoadmap(state.selectedHypothesis.id, false);
      showToast('✓ Шаг маршрута отмечен выполненным');
    }
  } catch (err) {
    alert('Ошибка завершения шага: ' + err.message);
  }
}

// Модальное окно обратной связи (Критерий 3)
function openFeedbackModal(stepId, trialId, title) {
  document.getElementById('fb-step-id').value = stepId;
  document.getElementById('fb-trial-id').value = trialId;
  document.getElementById('feedback-trial-title').textContent = title;
  document.getElementById('feedback-modal').style.display = 'flex';
}

function closeFeedbackModal() {
  document.getElementById('feedback-modal').style.display = 'none';
}

function initRatingStars() {
  document.querySelectorAll('#rating-stars .star-btn').forEach(btn => {
    btn.onclick = () => {
      document.querySelectorAll('#rating-stars .star-btn').forEach(b => b.classList.remove('selected'));
      btn.classList.add('selected');
      state.feedbackSelectedRating = parseInt(btn.getAttribute('data-val'), 10);
    };
  });
}

async function handleFeedbackSubmit(event) {
  event.preventDefault();
  const stepId = document.getElementById('fb-step-id').value;
  const trialId = document.getElementById('fb-trial-id').value;
  const difficulty = document.getElementById('fb-difficulty').value;
  const takeaway = document.getElementById('fb-key-takeaway').value.trim();
  const readiness = document.getElementById('fb-readiness').value;

  const payload = {
    student_id: state.currentStudent.id,
    step_id: stepId,
    trial_id: trialId,
    rating_interest: state.feedbackSelectedRating,
    difficulty_level: difficulty,
    key_takeaway: takeaway,
    future_readiness: readiness
  };

  try {
    const res = await fetch('/api/v1/feedback/submit', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const json = await res.json();
    if (json.status !== 'success') return alert(json.message);
    if (json.status === 'success') {
      closeFeedbackModal();
      showToast('✓ ' + json.data.message);

      // Обновляем список гипотез и маршрут
      const hypRes = await fetch(`/api/v1/hypotheses?student_id=${state.currentStudent.id}`);
      const hypJson = await hypRes.json();
      state.hypotheses = hypJson.data;
      saveSession();
      renderHypotheses();
      await loadRoadmap(state.selectedHypothesis.id, false);
    }
  } catch (err) {
    alert('Ошибка отправки рефлексии: ' + err.message);
  }
}

// ================= КАБИНЕТ ПРОФОРИЕНТОЛОГА (Критерий 4) =================
async function loadCounselorData() {
  try {
    const res = await fetch('/api/v1/counselor/students');
    const json = await res.json();
    const students = json.data || [];
    const tbody = document.getElementById('counselor-students-table');
    tbody.innerHTML = '';

    if (students.length === 0) {
      tbody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--text-muted);">Пока нет зарегистрированных школьников. Пройдите диагностику в роли Школьника.</td></tr>`;
      return;
    }

    students.forEach(st => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td><strong>${escapeHtml(st.name)}</strong></td>
        <td>${escapeHtml(st.city)}, ${st.grade} класс</td>
        <td>${st.hypotheses_count} гипотез</td>
        <td>${st.roadmaps_count} активных</td>
        <td>
          <div style="display: flex; align-items: center; gap: 8px;">
            <div style="flex-grow: 1; height: 6px; background: #e2e8f0; border-radius: 3px;">
              <div style="width: ${st.avg_progress}%; height: 100%; background: var(--success); border-radius: 3px;"></div>
            </div>
            <span>${st.avg_progress}%</span>
          </div>
        </td>
        <td>
          <button class="btn btn-outline btn-sm">
            👁 Маршруты
          </button>
        </td>
      `;
      tr.querySelector('button').onclick = () => openCounselorStudentDetails(st.id, st.name);
      tbody.appendChild(tr);
    });
  } catch (err) {
    console.error('Ошибка загрузки данных профориентолога:', err);
  }
}

async function openCounselorStudentDetails(studentId, name) {
  state.counselorSelectedStudent = studentId;
  const container = document.getElementById('counselor-student-details');
  container.style.display = 'block';
  document.getElementById('counselor-student-heading').textContent = `Маршруты и гипотезы: ${name}`;

  try {
    const res = await fetch(`/api/v1/counselor/students/${studentId}/roadmaps`);
    const json = await res.json();
    const content = document.getElementById('counselor-student-content');
    content.innerHTML = '';

    const roadmaps = json.data.roadmaps || [];
    if (roadmaps.length === 0) {
      content.innerHTML = `<div style="color: var(--text-muted); padding: 10px;">У школьника пока нет открытых маршрутов.</div>`;
      return;
    }

    state.counselorName = name;
    for (const f of json.data.feedbacks) {
      const note = document.createElement('p');
      note.className = 'opportunity';
      note.textContent = [f.profession_title, f.title, f.rating_interest + '/5', f.difficulty_level,
        {yes:'Хочу продолжать', no:'Не хочу продолжать', doubt:'Сомневаюсь'}[f.future_readiness],
        f.key_takeaway].join(' · ');
      content.append(note);
    }

    roadmaps.forEach(rm => {
      const rmDiv = document.createElement('div');
      rmDiv.style.marginBottom = '20px';
      rmDiv.innerHTML = `
        <h4 style="margin-bottom: 8px; color: var(--primary);">Профессия: ${rm.profession_title} (Прогресс: ${rm.progress_percentage}%)</h4>
        <div class="timeline">
          ${rm.steps.map(s => `
            <div class="timeline-step ${s.status === 'completed' ? 'completed' : 'in-progress'}">
              <div class="step-marker">
                <div class="step-circle">${s.status === 'completed' ? '✓' : s.stage_number}</div>
                <div class="step-line"></div>
              </div>
              <div class="step-content">
                <div style="display: flex; justify-content: space-between;">
                  <span class="step-title">${escapeHtml(s.title)}</span>
                  <button class="btn btn-outline btn-sm" style="color: var(--danger); border-color: #fca5a5;" onclick="deleteCounselorStep('${s.id}')">Удалить</button>
                </div>
                <div class="step-desc">${escapeHtml(s.description)}</div>
                <div class="step-meta">
                  <span class="badge badge-org">🏢 ${escapeHtml(s.organization_name)}</span>
                  ${s.is_custom_by_counselor ? '<span class="badge badge-custom">✏️ Задано профориентологом</span>' : ''}
                </div>
                ${s.counselor_note ? `<div style="font-size: 0.8rem; background: #fef9c3; padding: 4px 8px; border-radius: 6px;">Рекомендация: ${escapeHtml(s.counselor_note)}</div>` : ''}
              </div>
            </div>
          `).join('')}
        </div>
      `;
      const add = document.createElement('button');
      add.className = 'btn btn-primary btn-sm';
      add.textContent = 'Добавить шаг';
      add.onclick = () => openAddStepModal(rm);
      rmDiv.querySelector('h4').after(add);
      rmDiv.querySelectorAll('.timeline-step').forEach((el, i) => {
        const edit = document.createElement('button');
        edit.className = 'btn btn-outline btn-sm';
        edit.textContent = 'Изменить';
        edit.onclick = () => openAddStepModal(rm, rm.steps[i]);
        el.querySelector('.step-content').append(edit);
      });
      content.appendChild(rmDiv);
    });
  } catch (err) {
    console.error('Ошибка деталей школьника:', err);
  }
}

function openAddStepModal(rm, step) {
  state.editStep = step?.id;
  document.getElementById('step-heading').textContent = (step ? 'Изменить шаг — ' : 'Добавить шаг — ') + rm.profession_title;
  document.getElementById('counselor-modal-roadmap-id').value = rm.id;
  document.getElementById('cs-step-title').value = step?.title || '';
  document.getElementById('cs-step-desc').value = step?.description || '';
  document.getElementById('cs-step-note').value = step?.counselor_note || '';
  document.getElementById('cs-due').value = step?.due_date || '';
  for (const key of ['org','city']) {
    const field = document.getElementById('cs-step-' + key);
    field.disabled = Boolean(step);
    field.value = step?.[key === 'org' ? 'organization_name' : 'organization_city'] || '';
  }
  document.getElementById('add-step-modal').style.display = 'flex';
}

function closeAddStepModal() {
  document.getElementById('add-step-modal').style.display = 'none';
}

async function handleAddStepSubmit(event) {
  event.preventDefault();
  const roadmapId = document.getElementById('counselor-modal-roadmap-id').value;
  const title = document.getElementById('cs-step-title').value.trim();
  const desc = document.getElementById('cs-step-desc').value.trim();
  const org = document.getElementById('cs-step-org').value.trim();
  const city = document.getElementById('cs-step-city').value.trim();
  const note = document.getElementById('cs-step-note').value.trim();

  const payload = {
    roadmap_id: roadmapId,
    title: title,
    description: desc,
    organization_name: org,
    organization_city: city,
    counselor_note: note,
    format: 'очно'
  };

  try {
    payload.due_date = document.getElementById('cs-due').value;
    const url = '/api/v1/counselor/roadmaps/steps';
    const res = await fetch(state.editStep ? url + '/' + state.editStep : url, {
      method: state.editStep ? 'PUT' : 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    const json = await res.json();
    if (json.status === 'success') {
      closeAddStepModal();
      showToast('Шаг сохранён');
      loadCounselorData();
      openCounselorStudentDetails(state.counselorSelectedStudent, state.counselorName);
    } else alert(json.message);
  } catch (err) {
    alert('Ошибка добавления шага: ' + err.message);
  }
}

async function deleteCounselorStep(stepId) {
  if (!confirm('Удалить данный шаг из маршрута?')) return;
  try {
    const res = await fetch(`/api/v1/counselor/roadmaps/steps/${stepId}`, { method: 'DELETE' });
    const json = await res.json();
    if (json.status === 'success') {
      loadCounselorData();
      openCounselorStudentDetails(state.counselorSelectedStudent, state.counselorName);
    } else alert(json.message);
  } catch (err) {
    alert('Ошибка удаления: ' + err.message);
  }
}

// ================= КАБИНЕТ ПАРТНЕРА (Критерий 6) =================
async function loadPartnerData() {
  try {
    const res = await fetch('/api/v1/partner/trials');
    const json = await res.json();
    const trials = json.data || [];
    const tbody = document.getElementById('partner-trials-table');
    tbody.innerHTML = '';

    trials.forEach(t => {
      const tr = document.createElement('tr');
      const slotsList = (t.available_slots || []).map(s => `• ${s.replace('T', ' ')}`).join('<br>');
      const isVerified = t.partner_verified;

      tr.innerHTML = `
        <td><strong>${t.title}</strong><br><small style="color: var(--text-muted);">${t.profession_title}</small></td>
        <td>${t.organization_name}<br><small style="color: var(--text-muted);">${t.organization_city}</small></td>
        <td><span class="badge">${t.format}</span></td>
        <td style="font-size: 0.8rem;">${slotsList || (t.is_active ? 'Нет будущих дат' : 'Неактивно')}</td>
        <td>
          <span class="status-dot ${isVerified ? 'dot-green' : 'dot-orange'}"></span>
          ${t.is_demo ? 'Демо · ' : ''}${isVerified ? `Проверено в кабинете (проверено ${t.verification_date || 'недавно'})` : 'Требует подтверждения'}
        </td>
        <td>
          <div style="display: flex; flex-direction: column; gap: 4px;">
            <button class="btn btn-outline btn-sm" onclick="verifyPartnerTrial('${t.id}', '${t.organization_id}')">
              ✓ Подтвердить
            </button>
            <button class="btn btn-outline btn-sm" onclick="addSlotPrompt('${t.id}')">
              ➕ Добавить слот
            </button>
          </div>
        </td>
      `;
      tbody.appendChild(tr);
    });
  } catch (err) {
    console.error('Ошибка загрузки программ партнера:', err);
  }
}

async function verifyPartnerTrial(trialId, orgId) {
  try {
    const res = await fetch(`/api/v1/partner/trials/${trialId}/verify`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ org_id: orgId })
    });
    const json = await res.json();
    if (json.status === 'success') {
      alert('Данные актуализированы и подтверждены!');
      loadPartnerData();
    } else alert(json.message);
  } catch (err) {
    alert('Ошибка подтверждения: ' + err.message);
  }
}

async function addSlotPrompt(trialId) {
  const slot = prompt('Дата по Екатеринбургу (ГГГГ-ММ-ДД ЧЧ:ММ)');
  if (!slot) return;

  try {
    const res = await fetch(`/api/v1/partner/trials/${trialId}/slots`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ slot: slot.trim() })
    });
    const json = await res.json();
    if (json.status === 'success') {
      alert(json.data.message);
      loadPartnerData();
    } else alert(json.message);
  } catch (err) {
    alert('Ошибка добавления слота: ' + err.message);
  }
}

function escapeHtml(str) {
  if (!str) return '';
  const el = document.createElement('div');
  el.textContent = str;
  return el.innerHTML;
}

