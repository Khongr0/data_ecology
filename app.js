const $ = (q) => document.querySelector(q),
  main = $("main"),
  dialog = $("dialog");
const esc = (x) =>
  String(x ?? "").replace(/[&<>"']/g, (c) => "&#" + c.charCodeAt(0) + ";");
let data,
  tab = "Обзор",
  search = "",
  sort = "name",
  params = "dark=90&budget=10&price=3&energy=0.02",
  timer;
const labels = {
  duplicate: "Дубликат",
  old: "Старая версия",
  backup: "Резерв",
  derived: "Производная",
  dark: "Без обращений",
  expired: "Срок истёк",
  missing: "Пропуск",
  invalid: "Номер полиса",
  conflict: "Противоречие",
  anomaly: "Аномалия",
};
const roles = {
  owner: "Владелец",
  admin: "Администратор",
  steward: "Стюард",
  auditor: "Аудитор",
};
function note(x) {
  let n = $("aside");
  n.hidden = false;
  n.textContent = x;
  clearTimeout(timer);
  timer = setTimeout(() => (n.hidden = true), 7500);
}
async function api(url, body, method = body === undefined ? "GET" : "POST") {
  const r = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json", "X-Eco": "1" },
    body: JSON.stringify(body),
  });
  const value = await r.json();
  if (!r.ok) {
    if (r.status === 401) login();
    throw Error(value.detail);
  }
  return value;
}
window.onunhandledrejection = (e) => {
  dialog.close();
  note(e.reason.message);
};
function login() {
  $("nav").innerHTML = "";
  main.innerHTML =
    '<section id="auth"><h1>Страховой реестр</h1><p>Управление жизненным циклом документов</p><form><input required name="name" pattern="[A-Za-z0-9_\\-]{3,30}" placeholder="Логин • латиница, цифры, _ или -"><input required type="password" minlength="10" name="pwd" placeholder="Пароль • от 10 символов"><button value="login">Войти</button><button value="signup">Регистрация</button></form></section>';
  $("form").onsubmit = async (e) => {
    e.preventDefault();
    await api(
      "/auth/" + e.submitter.value,
      Object.fromEntries(new FormData(e.target)),
    );
    refresh();
  };
}
async function refresh() {
  data = await api("/state?" + params);
  render();
}
function btn(title, action, style = "") {
  return (
    '<button class="' +
    style +
    '" onclick="' +
    action +
    '">' +
    esc(title) +
    "</button>"
  );
}
function render() {
  let { role, name } = data;
  let tabs = [
    "Обзор",
    "Реестр",
    ...(["admin", "auditor"].includes(role) ? ["Журнал"] : []),
    ...(role === "admin" ? ["Управление"] : []),
  ];
  $("nav").innerHTML =
    esc(name) +
    " · " +
    roles[role] +
    " " +
    tabs
      .map((t) =>
        btn(t, "tab='" + t + "';history.replaceState(null,'','/');refresh()"),
      )
      .join("") +
    '<a href="/author">Об авторе</a>' +
    btn("Выйти", "api('/logout',{}).then(()=>location.href='/')");
  if (location.pathname === "/author") {
    main.innerHTML =
      "<section><h1>Об авторе</h1>Финансовый университет при Правительстве РФ<br>ФИО, группа и контакт — заполнить перед сдачей.<p>Опыт проекта — разработка API на Python, отображение объектов SQLAlchemy в PostgreSQL, анализ рядов MongoDB и тестирование восстановления.</p>13.12.2026 — 13.12.2026</section>";
    return;
  }
  main.innerHTML = data.online
    ? ""
    : "<section>MongoDB недоступна. История временно не сохраняется.</section>";
  if (tab === "Обзор") overview();
  if (tab === "Реестр") catalog();
  if (tab === "Журнал") {
    main.innerHTML +=
      "<section><h2>События UTC</h2><pre>" +
      esc(data.logs.join("\n")) +
      "</pre></section>";
  }
  if (tab === "Управление") admin();
}
function bars(values, max = Math.max(...Object.values(values), 1)) {
  return (
    Object.entries(values)
      .map(
        ([k, v]) =>
          esc(k) + " · " + v + '<i style="width:' + (100 * v) / max + '%"></i>',
      )
      .join("") || "Нет данных"
  );
}
function field(name, title, value = "", type = "text") {
  return (
    "<label>" +
    title +
    '<input name="' +
    name +
    '" type="' +
    type +
    '" step="any" value="' +
    esc(value) +
    '"></label>'
  );
}
function select(name, title, list, v) {
  return (
    "<label>" +
    title +
    '<select name="' +
    name +
    '">' +
    list
      .map(
        (x) =>
          "<option " + (x === v ? "selected" : "") + ">" + esc(x) + "</option>",
      )
      .join("") +
    "</select></label>"
  );
}
function download(url, name) {
  let a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
}
function overview() {
  let s = data.stats,
    p = Object.fromEntries(new URLSearchParams(params));
  main.innerHTML +=
    '<h1>Состояние портфеля</h1><form id="rates">' +
    Object.entries({
      dark: "Без обращений, дни",
      budget: "Бюджет, МиБ",
      price: "₽ / ГБ в месяц",
      energy: "кВт·ч / ГБ в месяц",
    })
      .map(([k, t]) => field(k, t, p[k], "number"))
      .join("") +
    "<button>Пересчитать</button></form>" +
    '<div class="grid"><article>Индекс экологичности<big>' +
    (s.index ?? "—") +
    "</big>из 100 • " +
    s.n +
    " объектов • " +
    data.users +
    " пользователей</article><article>Объём, байт<big>" +
    s.total.bytes +
    "</big>Возраст " +
    s.average.toFixed(1) +
    " дня в среднем, до " +
    s.maximum +
    " дн. • Сжатие ×" +
    s.compression.toFixed(2) +
    "</article><article>Потенциал удаления, байт<big>" +
    s.release.bytes +
    "</big>Проверить основания и запросить подтверждение</article></div>" +
    '<div class="grid"><article><h3>Признаки, % записей</h3>' +
    bars(
      Object.fromEntries(
        Object.entries(s.percent).map(([k, v]) => [labels[k], v]),
      ),
      100,
    ) +
    "</article><article>" +
    Object.entries(s.groups)
      .map(
        ([k, v], i) =>
          "<h3>" +
          ["Тип", "Категория", "Подразделение"][i] +
          ", байт</h3>" +
          bars(v),
      )
      .join("") +
    "</article><article><h3>История • индекс и объём</h3><small>Зелёный — баллы из 100, синий — байты относительно пика</small><br>" +
    data.trend
      .slice(-8)
      .reverse()
      .map(
        (t) =>
          esc(t.time.slice(5, 19).replace("T", " ")) +
          " • " +
          (t.index ?? "—") +
          " / " +
          t.volume +
          ' Б<i style="width:' +
          (t.index ?? 0) +
          '%"></i><i style="background:#345f91;height:4px;width:' +
          (100 * t.volume) /
            Math.max(1, ...data.trend.map((point) => point.volume)) +
          '%"></i>',
      )
      .join("") +
    "</article></div>" +
    "<section><h2>Хранение за месяц</h2><table><tr><th>Группа</th><th>Байт</th><th>₽</th><th>кВт·ч</th></tr>" +
    Object.entries({
      total: "Все",
      idle: "Без обращений",
      redundant: "Избыточные",
      waste: "Объединение",
      release: "Прогноз экономии",
    })
      .map(
        ([k, v]) =>
          "<tr><td>" +
          v +
          "</td><td>" +
          s[k].bytes +
          "</td><td>" +
          s[k].rub.toPrecision(5) +
          "</td><td>" +
          s[k].kwh.toPrecision(5) +
          "</td></tr>",
      )
      .join("") +
    "</table><p>В реестре проверьте совпадения SHA-256, исправьте реквизиты и рассмотрите заявки. Архив остаётся в объёме.</p>" +
    btn(
      "Скачать отчёт JSON",
      "download('data:application/json;charset=utf-8,'+encodeURIComponent(JSON.stringify({stats:data.stats,trend:data.trend,rows:data.rows,params},null,2)),'report.json')",
    ) +
    "</section>";
  $("#rates").onsubmit = (e) => {
    e.preventDefault();
    params = new URLSearchParams(new FormData(e.target)).toString();
    refresh();
  };
}
function catalog() {
  main.innerHTML +=
    "<h1>Реестр документов</h1>" +
    (["owner", "admin"].includes(data.role)
      ? btn("Добавить / импорт каталога", "editor()")
      : "") +
    '<section><input id="query" placeholder="Поиск по любому полю" value="' +
    esc(search) +
    '">' +
    field("min", "От, байт", 0, "number") +
    field("max", "До, байт", "", "number") +
    field("until", "Обращение не позже", "", "date") +
    select(
      "sort",
      "Сортировать",
      ["name", "size", "access", "risk", "created", "category"],
      sort,
    ) +
    btn("↕", "reverse=!reverse;table()") +
    '<div id="rows"></div></section>';
  main.oninput = () => {
    if ($("#rows")) table();
  };
  table();
  if (data.role === "steward") {
    main.insertAdjacentHTML(
      "beforeend",
      "<section><h2>Правила • дни без доступа / от создания</h2>" +
        Object.entries(data.rules)
          .map(
            ([k, v]) =>
              '<form class="rule">' +
              field("category", "Категория", k) +
              field("archive", "Архив", v[0], "number") +
              field("retain", "Хранить", v[1], "number") +
              "<button>Сохранить</button></form>",
          )
          .join("") +
        "</section>",
    );
    document.querySelectorAll(".rule").forEach(
      (f) =>
        (f.onsubmit = (e) => {
          e.preventDefault();
          run("/rule?" + new URLSearchParams(new FormData(f)));
        }),
    );
  }
}
let reverse = false;
function table() {
  search = $("#query").value.toLowerCase();
  sort = $("[name=sort]").value;
  const val = (k) => $("[name=" + k + "]").value;
  let rows = data.rows.filter(
    (x) =>
      Object.values(x).join(" ").toLowerCase().includes(search) &&
      x.size >= +val("min") &&
      (!val("max") || x.size <= +val("max")) &&
      (!val("until") || x.access <= val("until")),
  );
  rows.sort(
    (a, b) =>
      (reverse ? -1 : 1) *
      String(a[sort]).localeCompare(String(b[sort]), "ru", { numeric: true }),
  );
  $("#rows").innerHTML = rows.length
    ? "<table><tr><th>Документ</th><th>Реквизиты</th><th>Байт</th><th>Обращение</th><th>Признаки</th><th>Решение</th></tr>" +
      rows
        .map(
          (x) =>
            "<tr><td>" +
            btn(x.name, "detail(" + data.rows.indexOf(x) + ")") +
            "<br>" +
            esc(x.owner) +
            " • v" +
            x.version +
            (x.archived ? " • Архив" : "") +
            "</td><td>" +
            esc(x.policy + " / " + x.category + " / " + x.department) +
            "</td><td>" +
            x.size +
            "</td><td>" +
            x.access +
            "</td><td>" +
            x.flags.map((k) => labels[k]).join(", ") +
            "</td><td>" +
            esc(x.action) +
            "<br><b>" +
            esc(
              { delete: "Заявка на удаление", archive: "Заявка на архив" }[
                x.request
              ],
            ) +
            "</b></td></tr>",
        )
        .join("") +
      "</table>"
    : "Совпадений нет";
}
async function run(url, body = {}, method = "POST") {
  let result = await api(url, body, method);
  dialog.close();
  await refresh();
  note(
    result?.sha
      ? "Проверено " + result.count + " • SHA-256 " + result.sha
      : "Готово",
  );
}
function popup(html) {
  dialog.innerHTML = btn("Закрыть", "dialog.close()") + html;
  dialog.showModal();
}
const fields = {
  name: "Имя",
  id: "Идентификатор",
  policy: "Полис",
  owner: "Владелец",
  department: "Отдел",
  category: "Категория",
  series: "Серия",
  version: "Версия",
  copy_type: "Назначение",
  limit: "Лимит",
  paid: "Выплата",
  created: "Создан",
  modified: "Изменён",
  access: "Последний доступ",
  sha: "SHA-256",
  kind: "Тип",
  hold: "Спор",
  archived: "Архив",
  request: "Заявка",
  verified: "Повтор подтверждён",
  size: "Байт",
  age: "Возраст, дни",
  flags: "Признаки",
  action: "Рекомендация",
  eligible: "Срок достигнут, спора нет",
  risk: "Число признаков",
};
function detail(i) {
  let x = data.rows[i],
    r = data.role;
  let buttons = {
    owner: ["read", "archive", "delete"],
    admin: [
      "read",
      ...(x.request ? ["approve"] : []),
      ...(x.archived ? ["unarchive"] : []),
    ],
    steward: ["read", "verify", "hold"],
    auditor: [],
  };
  popup(
    "<h2>" +
      esc(x.name) +
      "</h2>" +
      Object.entries(x)
        .map(
          ([k, v]) =>
            "<b>" +
            esc(fields[k] || k) +
            "</b> " +
            esc(
              Array.isArray(v)
                ? v.map((f) => labels[f]).join(", ")
                : typeof v === "boolean"
                  ? v
                    ? "да"
                    : "нет"
                  : v,
            ) +
            "<br>",
        )
        .join("") +
      buttons[r]
        .map((op) =>
          btn(
            {
              read: "Скачать",
              archive: "В архив",
              delete: "Запрос удаления",
              approve: "Исполнить заявку",
              hold: "Переключить спор",
              verify: "Подтвердить дубликат",
              unarchive: "Из архива",
            }[op],
            "act(" + i + ",'" + op + "')",
            op === "approve" ? "danger" : "",
          ),
        )
        .join("") +
      (["owner", "steward"].includes(r) && !x.archived
        ? btn("Изменить", "editor(" + i + ")")
        : ""),
  );
}
async function act(i, op) {
  let x = data.rows[i],
    url = "/record/" + x.id + "/" + op;
  if (
    op === "approve" &&
    !confirm("Подтвердить " + x.request + " для " + x.name + "?")
  )
    return;
  if (op === "read") {
    let v = await api(url, {});
    download("data:application/octet-stream;base64," + v, x.name);
    dialog.close();
    refresh();
  } else run(url + "?confirm=" + x.id);
}
function editor(i) {
  let x = data.rows[i] || {},
    d = new Date().toISOString().slice(0, 10);
  popup(
    '<h2>Карточка дела</h2><form id="edit">' +
      field("policy", "Полис INS-000000", x.policy) +
      field("department", "Подразделение", x.department) +
      select("category", "Категория", Object.keys(data.rules), x.category) +
      field("series", "Серия документа", x.series || "A") +
      field("version", "Версия", x.version || 1, "number") +
      select(
        "copy_type",
        "Копия",
        ["оригинал", "резерв", "производная"],
        x.copy_type,
      ) +
      field("limit", "Лимит, ₽", x.limit ?? 100000, "number") +
      field("paid", "Выплата, ₽", x.paid ?? 0, "number") +
      (x.id
        ? ""
        : field("created", "Создан", d, "date") +
          field("access", "Последний доступ", d, "date") +
          '<p>Даты задаются по источнику. Изменение берётся из файла.</p><label>Файлы<input type="file" multiple id="files"></label><label>Каталог<input type="file" webkitdirectory id="folder"></label>') +
      "<button>Сохранить</button></form>",
  );
  $("#edit").onsubmit = async (e) => {
    e.preventDefault();
    let m = Object.fromEntries(new FormData(e.target));
    if (x.id) return run("/edit/" + x.id, m, "PUT");
    let files = [...$("#files").files, ...$("#folder").files];
    if (!files.length) throw Error("Выберите файлы");
    let rows = await Promise.all(
      files.map(async (f) => {
        if (f.size > 4500000) throw Error("Максимум 4,5 МБ на файл");
        let body = await new Promise((ok, no) => {
          let r = new FileReader();
          r.onload = () => ok(r.result.split(",")[1]);
          r.onerror = () => no(Error("Источник недоступен"));
          r.readAsDataURL(f);
        });
        return {
          ...m,
          name: f.name,
          body,
          modified: new Date(f.lastModified).toISOString().slice(0, 10),
        };
      }),
    );
    run("/import", rows);
  };
}
function admin() {
  main.innerHTML +=
    "<section><h2>Копии реестра</h2>" +
    btn("Полная", "run('/backup/full')") +
    btn("Инкрементальная", "run('/backup/increment')") +
    data.copies
      .map(
        (n) =>
          "<p>" +
          esc(n) +
          " " +
          btn("Проверить", "run('/backup/verify?name=" + n + "')") +
          btn(
            "Восстановить",
            "confirm('Заменить реестр этой копией?')&&run('/backup/restore?confirm=true&name=" +
              n +
              "')",
            "danger",
          ) +
          "</p>",
      )
      .join("") +
    "</section><section><h2>Права доступа</h2>" +
    Object.entries(data.accounts)
      .map(
        ([n, r]) =>
          "<p>" +
          esc(n) +
          " • " +
          roles[r] +
          " " +
          (n === data.name || n === "admin"
            ? ""
            : Object.keys(roles)
                .map((k) =>
                  btn(roles[k], "run('/role?name=" + n + "&value=" + k + "')"),
                )
                .join("")) +
          "</p>",
      )
      .join("") +
    "</section>";
}
refresh().catch((e) => {
  if (!$("form")) note(e.message);
});
