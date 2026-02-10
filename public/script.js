const authView = document.getElementById('auth-view');
const appView = document.getElementById('app-view');
const loginForm = document.getElementById('login-form');
const registerForm = document.getElementById('register-form');
const tabLogin = document.getElementById('tab-login');
const tabRegister = document.getElementById('tab-register');
const feedback = document.getElementById('feedback');
const welcomeText = document.getElementById('welcome-text');

const dashboardView = document.getElementById('dashboard-view');
const bookFormView = document.getElementById('book-form-view');
const reservationsView = document.getElementById('reservations-view');

const openBookFormBtn = document.getElementById('open-book-form');
const openReservationsBtn = document.getElementById('open-reservations');
const backDashboard1 = document.getElementById('back-dashboard-1');
const backDashboard2 = document.getElementById('back-dashboard-2');
const cancelBookFormBtn = document.getElementById('cancel-book-form');
const logoutBtn = document.getElementById('logout-btn');

const categoriesGrid = document.getElementById('categories-grid');
const booksList = document.getElementById('books-list');
const reservationsList = document.getElementById('reservations-list');

const bookForm = document.getElementById('book-form');
const categorySelect = document.getElementById('book-category');
const addAuthorBtn = document.getElementById('add-author');
const authorsList = document.getElementById('authors-list');

const iconPalette = ['#8b5cf6', '#f97316', '#3b82f6', '#ec4899', '#ef4444', '#334155', '#f43f5e', '#6366f1', '#14b8a6'];

function setFeedback(message, type = 'success') {
  feedback.textContent = message;
  feedback.className = `feedback ${type}`;
}

async function api(url, options = {}) {
  const response = await fetch(url, {
    headers: { 'Content-Type': 'application/json' },
    ...options
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.error || 'Erro inesperado.');
  return data;
}

function showLoginTab() {
  tabLogin.classList.add('active');
  tabRegister.classList.remove('active');
  loginForm.classList.remove('hidden');
  registerForm.classList.add('hidden');
}

function showRegisterTab() {
  tabRegister.classList.add('active');
  tabLogin.classList.remove('active');
  registerForm.classList.remove('hidden');
  loginForm.classList.add('hidden');
}

function showView(view) {
  for (const page of [dashboardView, bookFormView, reservationsView]) {
    page.classList.add('hidden');
  }
  view.classList.remove('hidden');
}

function addAuthorInput(value = '') {
  const row = document.createElement('div');
  row.className = 'author-row';

  const input = document.createElement('input');
  input.type = 'text';
  input.name = 'author';
  input.required = true;
  input.placeholder = 'Nome do autor';
  input.value = value;

  const removeBtn = document.createElement('button');
  removeBtn.type = 'button';
  removeBtn.className = 'btn-muted';
  removeBtn.textContent = 'Remover';
  removeBtn.addEventListener('click', () => {
    if (authorsList.children.length > 1) {
      row.remove();
    }
  });

  row.append(input, removeBtn);
  authorsList.appendChild(row);
}

function getAuthorValues() {
  return [...authorsList.querySelectorAll('input[name="author"]')]
    .map((input) => input.value.trim())
    .filter(Boolean);
}

function renderCategories(categories, books) {
  categoriesGrid.innerHTML = '';
  const countByCategory = books.reduce((acc, book) => {
    acc[book.categoryId] = (acc[book.categoryId] || 0) + 1;
    return acc;
  }, {});

  categories.forEach((category, index) => {
    const card = document.createElement('article');
    card.className = 'category-card';
    const color = iconPalette[index % iconPalette.length];
    card.innerHTML = `
      <div class="category-icon" style="background:${color}">📚</div>
      <h4>${category.name}</h4>
      <p>${countByCategory[category.id] || 0} livros</p>
    `;
    categoriesGrid.appendChild(card);
  });
}

function renderBooks(books) {
  booksList.innerHTML = '';
  if (!books.length) {
    booksList.innerHTML = '<p>Nenhum livro cadastrado ainda.</p>';
    return;
  }

  books.forEach((book) => {
    const card = document.createElement('article');
    card.className = 'book-card';
    const cover = book.coverUrl ? `<img src="${book.coverUrl}" alt="Capa" style="width:100%;height:150px;object-fit:cover;border-radius:8px;margin-bottom:.6rem;"/>` : '';
    card.innerHTML = `
      ${cover}
      <h4>${book.title}</h4>
      <p><strong>Categoria:</strong> ${book.categoryName}</p>
      <p><strong>Autor(es):</strong> ${book.authors.join(', ')}</p>
      <p><strong>Ano:</strong> ${book.publicationYear} | <strong>ISBN:</strong> ${book.isbn}</p>
      <p>${book.description}</p>
      <button type="button" class="btn-primary reserve-btn">Reservar</button>
    `;
    card.querySelector('.reserve-btn').addEventListener('click', () => reserveBook(book.id));
    booksList.appendChild(card);
  });
}

function renderReservations(reservations) {
  reservationsList.innerHTML = '';
  if (!reservations.length) {
    reservationsList.innerHTML = '<p>Você ainda não possui reservas.</p>';
    return;
  }

  reservations.forEach((reservation) => {
    const card = document.createElement('article');
    card.className = 'reserve-card';
    card.innerHTML = `
      <p><strong>Livro:</strong> ${reservation.title}</p>
      <p><strong>Categoria:</strong> ${reservation.categoryName}</p>
      <p><strong>Status:</strong> ${reservation.status === 'active' ? 'Ativa' : 'Cancelada'}</p>
    `;

    if (reservation.status === 'active') {
      const cancelBtn = document.createElement('button');
      cancelBtn.type = 'button';
      cancelBtn.className = 'btn-muted';
      cancelBtn.textContent = 'Cancelar reserva';
      cancelBtn.addEventListener('click', () => cancelReservation(reservation.id));
      card.appendChild(cancelBtn);
    }

    reservationsList.appendChild(card);
  });
}

async function loadCategories() {
  const categories = await api('/api/categories');
  categorySelect.innerHTML = '';
  categories.forEach((category) => {
    const option = document.createElement('option');
    option.value = category.id;
    option.textContent = category.name;
    categorySelect.appendChild(option);
  });
  return categories;
}

async function loadBooks() {
  const books = await api('/api/books');
  renderBooks(books);
  return books;
}

async function loadReservations() {
  const reservations = await api('/api/reservations');
  renderReservations(reservations);
  return reservations;
}

async function reserveBook(bookId) {
  try {
    await api('/api/reservations', { method: 'POST', body: JSON.stringify({ bookId }) });
    setFeedback('Reserva realizada com sucesso.');
    await loadReservations();
  } catch (error) {
    setFeedback(error.message, 'error');
  }
}

async function cancelReservation(id) {
  try {
    await api(`/api/reservations/${id}/cancel`, { method: 'PATCH' });
    setFeedback('Reserva cancelada com sucesso.');
    await loadReservations();
  } catch (error) {
    setFeedback(error.message, 'error');
  }
}

loginForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const data = new FormData(loginForm);
  try {
    await api('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email: data.get('email'), password: data.get('password') })
    });
    setFeedback('Login realizado com sucesso.');
    await loadApp();
  } catch (error) {
    setFeedback(error.message, 'error');
  }
});

registerForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const data = new FormData(registerForm);
  try {
    await api('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({
        fullName: data.get('fullName'),
        email: data.get('email'),
        password: data.get('password')
      })
    });
    setFeedback('Cadastro realizado com sucesso.');
    await loadApp();
  } catch (error) {
    setFeedback(error.message, 'error');
  }
});

bookForm.addEventListener('submit', async (event) => {
  event.preventDefault();
  const data = new FormData(bookForm);
  try {
    await api('/api/books', {
      method: 'POST',
      body: JSON.stringify({
        title: data.get('title'),
        isbn: data.get('isbn'),
        publicationYear: Number(data.get('publicationYear')),
        description: data.get('description'),
        categoryId: Number(data.get('categoryId')),
        coverUrl: data.get('coverUrl') || null,
        authors: getAuthorValues()
      })
    });
    setFeedback('Livro cadastrado com sucesso.');
    bookForm.reset();
    authorsList.innerHTML = '';
    addAuthorInput();
    await refreshDashboardData();
    showView(dashboardView);
  } catch (error) {
    setFeedback(error.message, 'error');
  }
});

logoutBtn.addEventListener('click', async () => {
  try {
    await api('/api/auth/logout', { method: 'POST' });
  } catch (_) {
  }
  authView.classList.remove('hidden');
  appView.classList.add('hidden');
  setFeedback('Sessão finalizada.');
});

openBookFormBtn.addEventListener('click', () => showView(bookFormView));
openReservationsBtn.addEventListener('click', async () => {
  await loadReservations();
  showView(reservationsView);
});
backDashboard1.addEventListener('click', () => showView(dashboardView));
backDashboard2.addEventListener('click', () => showView(dashboardView));
cancelBookFormBtn.addEventListener('click', () => showView(dashboardView));
addAuthorBtn.addEventListener('click', () => addAuthorInput());
tabLogin.addEventListener('click', showLoginTab);
tabRegister.addEventListener('click', showRegisterTab);

async function refreshDashboardData() {
  const [categories, books] = await Promise.all([loadCategories(), loadBooks()]);
  renderCategories(categories, books);
}

async function loadApp() {
  try {
    const { user } = await api('/api/me');
    if (!user) {
      authView.classList.remove('hidden');
      appView.classList.add('hidden');
      return;
    }

    authView.classList.add('hidden');
    appView.classList.remove('hidden');
    welcomeText.textContent = `Olá, ${user.fullName}`;

    if (!authorsList.children.length) addAuthorInput();

    await refreshDashboardData();
    await loadReservations();
    showView(dashboardView);
  } catch (error) {
    setFeedback(error.message, 'error');
  }
}

loadApp();
