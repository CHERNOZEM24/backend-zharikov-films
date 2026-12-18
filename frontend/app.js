//вход идёт через cookie сесси
let myId = null;
let myName = "";
let editingId = null;

const $ = (id) => document.getElementById(id);

//значение cookie по имени
function getCookie(name) {
  const part = document.cookie.split("; ").find((row) => row.startsWith(name + "="));
  return part ? decodeURIComponent(part.split("=")[1]) : "";
}

function errorText(status, data) {
  if (status === 400) return "Неверные данные: " + data.error + " (поле: " + data.field + ")";
  if (status === 401) return "Нужно войти: логин или пароль неверны";
  if (status === 403) return "Это чужая запись, её нельзя менять";
  if (status === 404) return "Не найдено";
  if (status === 409) return data.error;
  return "Ошибка сервера (" + status + ")";
}

// Один запрос к API
async function request(url, method = "GET", body = null) {
  const headers = { "Content-Type": "application/json" };
  if (method !== "GET") headers["X-CSRFToken"] = getCookie("csrftoken");
  const response = await fetch(url, {
    method: method,
    headers: headers,
    body: body ? JSON.stringify(body) : null,
  });
  if (response.status === 204) return null;
  const data = await response.json();
  if (!response.ok) throw new Error(errorText(response.status, data));
  return data;
}

// Выполняет действие и показывает ошибку
async function run(action) {
  $("error").textContent = "";
  try {
    await action();
  } catch (e) {
    $("error").textContent = e.message;
  }
}

function showLoggedIn() {
  $("login-form").hidden = true;
  $("user").hidden = false;
  $("movie-form").hidden = false;
  $("whoami").textContent = "Вы вошли как " + myName;
}

function showLoggedOut() {
  myId = null;
  myName = "";
  resetForm();
  $("login-form").hidden = false;
  $("user").hidden = true;
  $("movie-form").hidden = true;
}


function startEdit(movie) {
  editingId = movie.id;
  $("form-title").textContent = "Изменить фильм";
  $("form-submit").textContent = "Сохранить";
  $("form-cancel").hidden = false;
  $("title").value = movie.title;
  $("year").value = movie.year;
  $("genre").value = movie.genre;
  $("movie-form").scrollIntoView();
}

function resetForm() {
  editingId = null;
  $("movie-form").reset();
  $("form-title").textContent = "Добавить фильм";
  $("form-submit").textContent = "Добавить";
  $("form-cancel").hidden = true;
}


async function loadList() {
  const movies = await request("/api/movies?limit=50");
  $("list").replaceChildren();
  for (const movie of movies) {
    const li = document.createElement("li");

    const link = document.createElement("a");
    link.href = "#movie-" + movie.id;
    link.textContent = movie.title;
    li.append(link, " (" + movie.year + ", " + movie.genre + ") ");

    if (movie.owner_id === myId) {
      const edit = document.createElement("button");
      edit.textContent = "Изменить";
      edit.onclick = () => startEdit(movie);

      const del = document.createElement("button");
      del.textContent = "Удалить";
      del.onclick = () => run(async () => {
        await request("/api/movies/" + movie.id, "DELETE");
        await route();
      });
      li.append(edit, " ", del);
    }
    $("list").append(li);
  }
}


async function showDetail(id) {
  const movie = await request("/api/movies/" + id);
  $("detail-title").textContent = movie.title;
  $("detail-meta").textContent = movie.year + ", " + movie.genre;

  const ratings = await request("/api/movies/" + id + "/ratings");
  $("ratings").replaceChildren();
  if (ratings.length === 0) {
    const empty = document.createElement("li");
    empty.textContent = "Оценок пока нет";
    $("ratings").append(empty);
  }
  for (const rating of ratings) {
    const li = document.createElement("li");
    li.textContent = rating.viewer + ": " + rating.score + "/10" +
      (rating.review ? " — " + rating.review : "");
    $("ratings").append(li);
  }

  $("rating-form").hidden = myId === null;
  $("viewer").value = myName;
}

async function route() {
  const match = location.hash.match(/^#movie-(\d+)$/);
  $("list-view").hidden = !!match;
  $("detail-view").hidden = !match;
  if (match) {
    await showDetail(match[1]);
  } else {
    await loadList();
  }
}


async function login(username, password) {
  const me = await request("/auth/session", "POST", { username: username, password: password });
  myId = me.id;
  myName = me.username;
  showLoggedIn();
  await route();
}

$("login-form").onsubmit = (event) => {
  event.preventDefault();
  run(() => login($("username").value, $("password").value));
};

$("register").onclick = () => run(async () => {
  const username = $("username").value;
  const password = $("password").value;
  await request("/auth/register", "POST", { username: username, password: password });
  await login(username, password);
});

$("logout").onclick = () => run(async () => {
  await request("/auth/logout", "POST");
  showLoggedOut();
  await route();
});


$("movie-form").onsubmit = (event) => {
  event.preventDefault();
  run(async () => {
    const body = {
      title: $("title").value,
      year: Number($("year").value),
      genre: $("genre").value,
    };
    if (editingId) {
      await request("/api/movies/" + editingId, "PATCH", body);
    } else {
      await request("/api/movies", "POST", body);
    }
    resetForm();
    await route();
  });
};

$("form-cancel").onclick = resetForm;

$("rating-form").onsubmit = (event) => {
  event.preventDefault();
  const id = location.hash.replace("#movie-", "");
  run(async () => {
    await request("/api/movies/" + id + "/ratings", "POST", {
      viewer: $("viewer").value,
      score: Number($("score").value),
      review: $("review").value,
    });
    $("score").value = "";
    $("review").value = "";
    await showDetail(id);
  });
};

window.onhashchange = () => run(route);

async function init() {
  try {
    const me = await request("/auth/me");
    myId = me.id;
    myName = me.username;
    showLoggedIn();
  } catch (e) {
  }
  await route();
}
run(init);
