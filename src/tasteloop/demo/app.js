"use strict";

const byId = (id) => document.getElementById(id);
const status = byId("status");
const errorMessage = byId("error");
const reload = byId("reload");
const queryFields = byId("query-fields");
const sessionFields = byId("session-fields");
const results = byId("results");
const policies = byId("policies");
const budget = byId("budget");
const eta = byId("eta");
const vegetarian = byId("vegetarian");
const maximum = 9223372036854775807n;
const brl = new Intl.NumberFormat("pt-BR");
let csrfToken;

const titles = {
  A: "A · Popularidade sintética",
  B: "B · Personalização",
};

class RequestError extends Error {
  constructor(code) {
    super();
    this.code = code;
  }
}

async function request(path, body, token) {
  const options = { credentials: "same-origin", cache: "no-store", mode: "same-origin" };
  if (body !== undefined) {
    options.method = "POST";
    options.headers = { "Content-Type": "application/json" };
    if (token) options.headers["X-CSRF-Token"] = token;
    options.body = body;
  }
  const response = await fetch(path, options);
  if (!response.ok) throw new RequestError(response.status);
  return JSON.parse(await response.text(), (_key, value, context) => {
    if (typeof value === "number" && Number.isInteger(value) && !Number.isSafeInteger(value)) {
      // The API uses signed 64-bit integers, including for centavos.
      if (!/^-?\d+$/.test(context?.source ?? "")) throw new Error("Imprecise integer");
      return BigInt(context.source);
    }
    return value;
  });
}

function reportError(message, canReload = false) {
  status.textContent = "";
  errorMessage.hidden = false;
  errorMessage.textContent = message;
  reload.hidden = !canReload;
}

function startOperation(message) {
  errorMessage.hidden = true;
  errorMessage.textContent = "";
  reload.hidden = true;
  status.textContent = message;
}

function requestFailed(error, canReload = false) {
  switch (error.code) {
    case 401:
      csrfToken = undefined;
      byId("new-session").hidden = true;
      byId("recommendations").hidden = true;
      results.hidden = true;
      reportError("A sessão expirou ou foi encerrada. Recarregue para iniciar outra.", true);
      reload.focus();
      break;
    case 403:
      reportError("Não foi possível validar a sessão nesta página. Recarregue e tente novamente.", true);
      break;
    case 422:
      reportError("Entrada inválida. Confira os campos e tente novamente.");
      break;
    case 429:
      reportError("Limite de consultas atingido. Aguarde um minuto e tente novamente.", canReload);
      break;
    default:
      reportError("Falha na requisição. Verifique se o servidor local está disponível e tente novamente.", canReload);
  }
}

function money(value) {
  const cents = BigInt(value);
  const fraction = String(cents % 100n).padStart(2, "0");
  return `R$ ${brl.format(cents / 100n)},${fraction}`;
}

function contextLabel(context) {
  const option = Array.from(byId("area").options).find((item) => item.value === context.area_id);
  const area = option?.textContent ?? context.area_id;
  const diet = context.vegetarian_required ? "vegetariana obrigatória" : "sem exigência vegetariana";
  const categories = context.preferred_categories.join(", ") || "nenhuma categoria declarada";
  return `${area} · até ${money(context.max_total_cents)} com entrega · até ${context.max_eta_minutes} min · ${diet} · Preferências: ${categories}.`;
}

function useSession(session, moveFocus = false) {
  byId("profile").textContent = `Perfil da sessão: ${contextLabel(session.profile)}`;
  vegetarian.checked = session.profile.vegetarian_required === true;
  vegetarian.disabled = vegetarian.checked;
  byId("diet-note").hidden = !vegetarian.checked;
  csrfToken = session.csrf_token;
  byId("new-session").hidden = true;
  byId("recommendations").hidden = false;
  queryFields.disabled = false;
  status.textContent = "Sessão ativa.";
  if (moveFocus) byId("area").focus();
}

async function recoverSession() {
  startOperation("Verificando a sessão…");
  try {
    useSession(await request("/api/session"));
  } catch (error) {
    if (error.code !== 401) {
      requestFailed(error, true);
      return;
    }
    if (!navigator.locks) {
      reportError("Use um navegador com suporte à coordenação de abas para iniciar uma sessão.");
      return;
    }
    byId("new-session").hidden = false;
    sessionFields.disabled = !byId("persona").options.length;
    status.textContent = sessionFields.disabled
      ? "O catálogo configurado não oferece perfis fictícios."
      : status.dataset.staleCookie === "true"
        ? "A sessão anterior expirou ou foi encerrada. Escolha um perfil para iniciar outra."
        : "Escolha um perfil para iniciar uma sessão local.";
  }
}

function continueKeyboardAt(target) {
  if (document.activeElement === document.body) target.focus();
}

byId("session-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (sessionFields.disabled) return;
  const submitter = event.submitter;
  sessionFields.disabled = true;
  startOperation("Iniciando sessão…");
  try {
    const body = JSON.stringify({ persona_id: byId("persona").value });
    const session = await navigator.locks.request("tasteloop-session", async () => {
      // A tab that waited for the lock must check the browser's current cookie.
      try {
        return await request("/api/session");
      } catch (error) {
        if (error.code !== 401) throw error;
        return request("/api/session/recover", body);
      }
    });
    useSession(session, true);
  } catch (error) {
    if (error.code === 409) reportError("Já existe uma sessão. Recarregue para recuperá-la.", true);
    else requestFailed(error);
  } finally {
    sessionFields.disabled = false;
    if (submitter && !byId("new-session").hidden) continueKeyboardAt(submitter);
  }
});

function invalid(field, message) {
  field.setCustomValidity(message);
  field.setAttribute("aria-invalid", "true");
  field.reportValidity();
  throw new Error(message);
}

function queryBody() {
  const body = { policy: byId("policy").value };
  const area = byId("area").value;
  if (area) body.area_id = area;
  if (vegetarian.checked) body.vegetarian_required = true;

  const amounts = [];
  if (budget.value.trim()) {
    const match = /^(\d+)(?:[,.](\d{1,2}))?$/.exec(budget.value.trim());
    if (!match) invalid(budget, "Informe um valor em reais com até duas casas decimais.");
    const cents = BigInt(match[1]) * 100n + BigInt((match[2] ?? "").padEnd(2, "0"));
    if (cents > maximum) invalid(budget, "O orçamento informado excede o limite permitido.");
    amounts.push(`"max_total_cents":${cents}`);
  }
  if (eta.value.trim()) {
    const value = eta.value.trim();
    if (!/^\d+$/.test(value) || BigInt(value) < 1n || BigInt(value) > maximum) {
      invalid(eta, "Informe um prazo inteiro positivo dentro do limite permitido.");
    }
    amounts.push(`"max_eta_minutes":${BigInt(value)}`);
  }
  // Emit integers as JSON numbers without conversion through a JS double.
  return [JSON.stringify(body).slice(0, -1), ...amounts].join(",") + "}";
}

for (const field of [budget, eta]) {
  field.addEventListener("input", () => {
    field.setCustomValidity("");
    field.removeAttribute("aria-invalid");
  });
}

function element(tag, text) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  return node;
}

function offerCard(offer) {
  const card = element("li");
  card.className = "offer";
  const name = element("h4", offer.meal_name);
  const costs = element("p", `Item ${money(offer.price_cents)} · Frete ${money(offer.fee_cents)} · Total ${money(offer.total_cents)} · ETA ${offer.eta_minutes} min`);
  const details = element("details");
  const reasons = element("ul");
  for (const reason of offer.reasons) reasons.append(element("li", reason));
  details.append(element("summary", "Ver razões"), reasons);
  card.append(name, element("p", offer.restaurant_name), costs, details);
  return card;
}

function policyPanel(result) {
  const panel = element("section");
  panel.className = "policy";
  panel.append(element("h3", titles[result.requested_policy]));
  if (result.status === "fallback") {
    panel.append(element("p", "B usou a política A porque o perfil não tem categorias reconhecidas no catálogo."));
  }
  if (result.status === "empty") {
    panel.append(element("p", "Nenhuma oferta atende às condições aplicadas."));
  } else {
    const list = element("ol");
    for (const offer of result.items) list.append(offerCard(offer));
    panel.append(list);
  }
  return panel;
}

function render(data) {
  byId("applied").textContent = `Condições aplicadas: ${contextLabel(data.effective_context)} ` +
    `Referência simulada (UTC): ${data.reference_at}. Ofertas elegíveis: ${data.eligible_count}.`;
  policies.replaceChildren(...data.results.map(policyPanel));
  results.hidden = false;
  status.textContent = data.eligible_count === 0 ? "Nenhuma oferta elegível." : "Recomendações prontas.";
}

byId("query-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (queryFields.disabled) return;
  const submitter = event.submitter;
  results.hidden = true;
  policies.replaceChildren();
  let body;
  try {
    body = queryBody();
  } catch (error) {
    reportError(error.message);
    return;
  }
  queryFields.disabled = true;
  startOperation("Consultando ofertas…");
  try {
    render(await request("/api/recommendations", body, csrfToken));
  } catch (error) {
    requestFailed(error);
  } finally {
    queryFields.disabled = !csrfToken;
    if (!results.hidden) continueKeyboardAt(byId("results-title"));
    else if (csrfToken && submitter) continueKeyboardAt(submitter);
  }
});

recoverSession();
