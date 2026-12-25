const examples = {
  late: {
    client_id: "demo-001", limit_bal: 20000,
    status: [2, 2, -1, -1, -2, -2],
    bill: [3913, 3102, 689, 0, 0, 0],
    paid: [0, 689, 0, 0, 0, 0]
  },
  regular: {
    client_id: "demo-002", limit_bal: 180000,
    status: [-1, -1, -1, -1, -1, -1],
    bill: [8600, 16700, 11500, 9800, 13400, 11900],
    paid: [16700, 11500, 9800, 13400, 11900, 9600]
  }
};

const byId = id => document.getElementById(id);
const form = byId("application");
const example = byId("example");
const result = byId("result");
const months = ["Сентябрь", "Август", "Июль", "Июнь", "Май", "Апрель"];
const percent = new Intl.NumberFormat("ru-RU", { style: "percent", maximumFractionDigits: 2 });
const amount = new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 });

for (const month of months) {
  const row = byId("history").insertRow();
  const label = document.createElement("th");
  label.scope = "row";
  label.textContent = month;
  row.append(label);
  const status = document.createElement("select");
  status.name = "status";
  status.required = true;
  status.setAttribute("aria-label", month + ", статус");
  status.add(new Option("", ""));
  status.add(new Option("Код −2", "-2"));
  status.add(new Option("В срок", "-1"));
  status.add(new Option("Код 0", "0"));
  for (let delay = 1; delay <= 8; delay++) status.add(new Option(delay + " мес.", delay));
  row.insertCell().append(status);
  for (const name of ["bill", "paid"]) {
    const input = document.createElement("input");
    input.name = name;
    input.type = "number";
    input.inputMode = name === "bill" ? "text" : "numeric";
    input.required = true;
    input.min = name === "bill" ? -10000000 : 0;
    input.max = 10000000;
    input.setAttribute("aria-label", month + (name === "bill" ? ", счёт" : ", платёж"));
    row.insertCell().append(input);
  }
}

function readForm() {
  const fields = new FormData(form);
  return {
    client_id: fields.get("client_id"),
    limit_bal: Number(fields.get("limit_bal")),
    status: fields.getAll("status").map(Number),
    bill: fields.getAll("bill").map(Number),
    paid: fields.getAll("paid").map(Number)
  };
}

function drawChart({ bill, paid }) {
  const svg = byId("plot");
  svg.replaceChildren();
  function add(tag, attributes, text = "") {
    const element = document.createElementNS(svg.namespaceURI, tag);
    for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, value);
    element.textContent = text;
    svg.append(element);
  }
  const numbers = [...bill, ...paid];
  if ([...form.querySelectorAll("td input")].some(input => !input.validity.valid)) {
    add("text", { x: 164, y: 66, "text-anchor": "middle" }, "Заполните суммы за все месяцы");
    return;
  }
  const high = Math.max(0, ...numbers);
  const low = Math.min(0, ...numbers);
  const y = n => 101 - 88 * (n - low) / (high - low || 1);
  const marks = low < 0 && high > 0 ? [low, 0, high] : [low, (low + high) / 2, high];
  let last = Infinity;
  for (const mark of marks) {
    if (last - y(mark) < 14) continue;
    add("line", { x1: 69, x2: 327, y1: y(mark), y2: y(mark), stroke: "#dce3ee" });
    add("text", { x: 62, y: y(mark) + 4, "text-anchor": "end" }, amount.format(mark));
    last = y(mark);
  }
  months.forEach((month, i) => {
    const x = 305 - i * 43;
    add("text", { x, y: 124, "text-anchor": "middle" }, month.slice(0, 3));
    for (const [series, value] of [bill[i], paid[i]].entries()) {
      add("rect", {
        x: x - 12 + series * 13, y: Math.min(y(value), y(0)), rx: 2,
        width: 11, height: Math.abs(y(value) - y(0)), class: series ? "paid" : "bill"
      });
    }
  });
}

function setResult(state, title, message) {
  result.dataset.state = state;
  byId("value").textContent = "···";
  byId("status").textContent = title;
  byId("message").textContent = message;
  byId("marker").setAttribute("visibility", "hidden");
  byId("metadata").hidden = true;
}

function refresh() {
  setResult("idle", "Ожидает расчёта", "Проверьте данные и нажмите «Рассчитать риск».");
  drawChart(readForm());
}

function loadExample(data) {
  for (const name of ["limit_bal", "client_id"]) form.elements[name].value = data?.[name] ?? "";
  for (const name of ["bill", "paid", "status"]) {
    form.elements[name].forEach((input, i) => { input.value = data?.[name][i] ?? ""; });
  }
  refresh();
}

function showPrediction({ probability, threshold, prediction, variant, model_version }) {
  if (![probability, threshold].every(n => Number.isFinite(n) && n >= 0 && n <= 1)
      || ![0, 1].includes(prediction) || !variant || !model_version) {
    throw new Error("Сервис вернул неполную оценку. Повторите расчёт.");
  }
  if (prediction) {
    setResult("high", "Риск достиг порога", "Направьте заявку на дополнительную проверку.");
  } else {
    setResult("low", "Риск ниже порога", "Модель не выявила повышенного риска.");
  }
  byId("value").textContent = percent.format(probability);
  byId("arc").setAttribute("stroke-dasharray", probability * 100 + " 101");
  byId("marker").setAttribute("transform", "rotate(" + threshold * 180 + " 140 134)");
  byId("marker").setAttribute("visibility", "visible");
  byId("threshold").textContent = percent.format(threshold);
  byId("version").textContent = model_version;
  byId("variant").textContent = variant;
  byId("metadata").hidden = false;
}

form.addEventListener("submit", async event => {
  event.preventDefault();
  const request = readForm();
  byId("fields").disabled = example.disabled = true;
  byId("submit-label").textContent = "Считаем…";
  setResult("busy", "Идёт расчёт", "Ожидаем ответ модели.");
  if (window.matchMedia("(max-width: 880px)").matches) result.scrollIntoView({ block: "start" });
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 12000);
  try {
    const response = await fetch("/api/predict", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(request),
      signal: controller.signal
    });
    if (response.status === 422) throw new Error("Проверьте код клиента и значения в таблице.");
    if (response.status === 401 || response.status === 403) throw new Error("Нет доступа к сервису. Проверьте настройку ключа API.");
    if (response.status === 429) throw new Error("Слишком много запросов. Повторите расчёт через минуту.");
    if (!response.ok) throw new Error("Сервис временно недоступен. Повторите расчёт позже.");
    showPrediction(await response.json());
  } catch (error) {
    const message = error.constructor === Error ? error.message : "Нет ответа от сервиса. Проверьте подключение и повторите расчёт.";
    setResult("error", "Ошибка расчёта", message);
  } finally {
    clearTimeout(timeout);
    byId("fields").disabled = example.disabled = false;
    byId("submit-label").textContent = "Рассчитать риск";
  }
});

form.addEventListener("input", () => {
  example.value = "custom";
  refresh();
});
example.addEventListener("change", () => loadExample(examples[example.value]));
byId("clear").addEventListener("click", () => {
  example.value = "custom";
  loadExample();
  form.elements.client_id.focus();
});
byId("help").addEventListener("click", () => byId("guide").showModal());
byId("close").addEventListener("click", () => byId("guide").close());
loadExample(examples[example.value]);
