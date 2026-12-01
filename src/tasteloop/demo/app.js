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
let viewEpoch = 0;
let chatReference = null;
let chatBusy = false;
let chatRetryAt = 0;
let rankingFollowup = null;
const chat = byId("chat");
const chatInput = byId("chat-message");
const sessionEvents = typeof BroadcastChannel === "function"
  ? new BroadcastChannel("tasteloop-session-events") : null;

const titles = {
  A: "A · Popularidade sintética",
  B: "B · Personalização",
};

class RequestError extends Error {
  constructor(code, detail, retryAfter) {
    super();
    this.code = code;
    this.detail = detail;
    this.retryAfter = retryAfter;
  }
}

async function request(path, body, token, withExposure = false) {
  const options = { credentials: "same-origin", cache: "no-store", mode: "same-origin" };
  if (body !== undefined) {
    options.method = "POST";
    options.headers = { "Content-Type": "application/json" };
    if (token) options.headers["X-CSRF-Token"] = token;
    options.body = body;
  }
  const response = await fetch(path, options);
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail;
    throw new RequestError(response.status, detail, response.headers.get("Retry-After"));
  }
  if (response.status === 204) return null;
  const data = JSON.parse(await response.text(), (_key, value, context) => {
    if (typeof value === "number" && Number.isInteger(value) && !Number.isSafeInteger(value)) {
      // The API uses signed 64-bit integers, including for centavos.
      if (!/^-?\d+$/.test(context?.source ?? "")) throw new Error("Imprecise integer");
      return BigInt(context.source);
    }
    return value;
  });
  return withExposure ? { data, exposure: response.headers.get("X-TasteLoop-Exposure") } : data;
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
      rankingFollowup = null;
      viewEpoch += 1;
      chat.hidden = true;
      clearChat();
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
  if (moveFocus) byId("open-chat").focus();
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
        // The browser's shared cookie no longer authorizes a session.
        sessionEvents?.postMessage("session-invalidated");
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

sessionEvents?.addEventListener("message", (event) => {
  if (event.data !== "session-invalidated" || !csrfToken) return;
  requestFailed(new RequestError(401));
  reportError("A sessão foi invalidada em outra aba. Recarregue para verificar a sessão atual.", true);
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

const feedbackActions = {
  like: "Gostei", dislike: "Não gostei", click: "Tenho interesse",
  simulated_choice: "Escolher (simulação)",
};

function feedbackControls(exposure, policy, offer, comparisonKey) {
  const fields = element("fieldset");
  fields.className = "feedback-actions";
  fields.append(element("legend", "Feedback sobre a oferta"));
  const result = element("p");
  result.className = "feedback-receipt";
  result.tabIndex = -1;
  result.setAttribute("role", "status");
  const refresh = element("button", "Consultar novamente");
  refresh.className = "feedback-refresh";
  refresh.type = "button";
  refresh.hidden = true;
  const feedbackFollowup = policy === "B" && comparisonKey ? { comparisonKey, offer } : null;
  refresh.addEventListener("click", () => {
    rankingFollowup = feedbackFollowup;
    byId("query-form").requestSubmit();
  });
  const attempts = new Map();
  const completed = new Set();
  const controls = [];
  for (const [kind, label] of Object.entries(feedbackActions)) {
    const button = element("button", label);
    button.type = "button";
    button.setAttribute("aria-label", `${label} — ${offer.meal_name}`);
    controls.push([kind, button]);
    button.addEventListener("click", async () => {
      if (!csrfToken || fields.disabled || completed.has(kind)) return;
      if (!attempts.has(kind)) {
        const bytes = crypto.getRandomValues(new Uint8Array(16));
        attempts.set(kind, Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join(""));
      }
      const epoch = viewEpoch;
      fields.disabled = true;
      result.textContent = "Registrando feedback.";
      try {
        const receipt = await request("/api/feedback", JSON.stringify({
          event_id: attempts.get(kind), exposure_id: exposure, policy,
          offer_id: offer.offer_id, kind,
        }), csrfToken);
        if (epoch !== viewEpoch) return;
        completed.add(kind);
        const delta = `${receipt.weight_delta > 0 ? "+" : ""}${brl.format(receipt.weight_delta)}`;
        const next = chat.hidden
          ? "Consulte novamente para ver a lista atualizada."
          : "Reinicie a conversa para usar o perfil atualizado.";
        result.textContent = receipt.applied
          ? `“${label}” registrado para ${offer.meal_name}. Peso por categoria: ${delta}. ${next}`
          : "Você já registrou esse tipo de feedback para a oferta hoje. O peso não mudou.";
        if (receipt.applied && chat.hidden && button.isConnected) {
          refresh.hidden = false;
          if (feedbackFollowup) rankingFollowup = feedbackFollowup;
        }
      } catch (error) {
        if (epoch !== viewEpoch) return;
        if (error.code === 401) requestFailed(error);
        else if (error.code === 409 || error.code === 404) {
          completed.add(kind);
          result.textContent = "Este feedback ficou indisponível. Consulte uma nova lista.";
        } else if (error.code === 429) requestFailed(error);
        else result.textContent = "O envio não foi confirmado. Tente o mesmo botão novamente.";
      } finally {
        fields.disabled = false;
        for (const [action, control] of controls) control.disabled = completed.has(action);
        if (epoch === viewEpoch && button.isConnected) {
          continueKeyboardAt(button.disabled ? result : button);
        }
      }
    });
    fields.append(button);
  }
  fields.append(result, refresh);
  return fields;
}

function offerCard(offer, exposure, policy, comparisonKey) {
  const card = element("li");
  card.className = "offer";
  const name = element("h4", offer.meal_name);
  const position = element("p", `${policy} · ${offer.position}º lugar`);
  position.className = "offer-position";
  const costs = element("p", `Total ${money(offer.total_cents)} · ${offer.eta_minutes} min`);
  const breakdown = element("p", `Item ${money(offer.price_cents)} · Frete ${money(offer.fee_cents)}`);
  const details = element("details");
  const reasons = element("ul");
  for (const reason of offer.reasons) reasons.append(element("li", reason));
  details.append(element("summary", "Ver razões"), reasons);
  card.append(position, name, element("p", offer.restaurant_name), costs, breakdown, details);
  if (exposure) card.append(feedbackControls(exposure, policy, offer, comparisonKey));
  return card;
}

function policyPanel(result, exposure, comparisonKey) {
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
    for (const offer of result.items) {
      list.append(offerCard(offer, exposure, result.requested_policy, comparisonKey));
    }
    panel.append(list);
  }
  return panel;
}

function render(data, exposure, followup) {
  byId("applied").textContent = `Condições aplicadas: ${contextLabel(data.effective_context)} ` +
    `Referência simulada (UTC): ${data.reference_at}. Ofertas elegíveis: ${data.eligible_count}.`;
  const comparisonKey = JSON.stringify(
    [data.snapshot_id, data.reference_at, data.effective_context],
    (_, value) => typeof value === "bigint" ? value.toString() : value,
  );
  const change = byId("ranking-change");
  change.hidden = true;
  change.textContent = "";
  const personalized = data.results.find((result) => result.requested_policy === "B");
  if (personalized && followup?.comparisonKey === comparisonKey) {
    const before = followup.offer;
    const after = personalized.items.find((offer) => offer.offer_id === before.offer_id);
    const movement = !after
      ? `saiu da lista (estava em ${before.position}º lugar)`
      : after.position === before.position
        ? `permaneceu em ${before.position}º lugar`
        : `passou do ${before.position}º para o ${after.position}º lugar`;
    change.textContent = `Na nova lista B, ${before.meal_name} ${movement}.`;
    change.hidden = false;
  }
  policies.replaceChildren(...data.results.map((result) => policyPanel(result, exposure, comparisonKey)));
  results.hidden = false;
  status.textContent = data.eligible_count === 0 ? "Nenhuma oferta elegível." : "Recomendações prontas.";
}

byId("query-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  if (queryFields.disabled) return;
  const submitter = event.submitter;
  const epoch = viewEpoch;
  const followup = rankingFollowup;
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
    const { data, exposure } = await request("/api/recommendations", body, csrfToken, true);
    if (epoch === viewEpoch) {
      render(data, exposure, followup);
      rankingFollowup = null;
    }
  } catch (error) {
    if (epoch === viewEpoch) requestFailed(error);
  } finally {
    queryFields.disabled = !csrfToken;
    if (epoch === viewEpoch) {
      if (!results.hidden) continueKeyboardAt(byId("results-title"));
      else if (csrfToken && submitter) continueKeyboardAt(submitter);
    }
  }
});

const questions = {
  budget_or_eta: "Você quis dizer orçamento em reais ou prazo em minutos?",
  budget: "Qual é o orçamento total em reais, incluindo a entrega?",
  eta: "Qual é o prazo máximo de entrega em minutos?",
  area: "Qual é a área de demonstração?",
  vegetarian: "Você exige uma opção vegetariana? Diga “vegetariana” ou “não precisa ser vegetariana”.",
};

const refusals = {
  unsupported_constraint: "Essa condição não está disponível. Informe outro filtro ou use o valor do perfil.",
  out_of_scope: "Posso apenas recomendar refeições do catálogo fictício por orçamento, prazo, área e exigência vegetariana.",
  unrecognized_request: "Não entendi o pedido. Experimente “até R$ 40, em 30 min, no Norte”.",
};

function syncChatControls() {
  byId("chat-fields").disabled = chatBusy || !csrfToken;
  byId("chat-reset").disabled = !chatReference;
}

function clearChat() {
  chatReference = null;
  chatInput.value = "";
  byId("chat-log").replaceChildren();
  byId("chat-results").replaceChildren();
  syncChatControls();
}

function chatLine(speaker, message) {
  byId("chat-log").append(element("p", `${speaker}: ${message}`));
}

function renderChat(data, exposure) {
  chatReference = data.conversation_id === null ? null : {
    conversation_id: data.conversation_id, revision: data.revision,
  };
  const { outcome, recommendation } = data;
  const mode = "Conversa offline por regras";
  if (outcome.status === "clarify") chatLine(mode, questions[outcome.clarification]);
  else if (outcome.status === "unsupported") chatLine(mode, refusals[outcome.unsupported_reason]);
  else {
    chatLine(mode, outcome.status === "empty" ? "Nenhuma oferta elegível." : "Recomendações prontas.");
    const heading = element("h3", "Resultado da conversa");
    heading.id = "chat-results-title";
    heading.tabIndex = -1;
    byId("chat-results").replaceChildren(
      heading,
      element("p", `Condições aplicadas: ${contextLabel(recommendation.effective_context)} ` +
        `Referência simulada (UTC): ${recommendation.reference_at}. ` +
        `Ofertas elegíveis: ${recommendation.eligible_count}.`),
      policyPanel(recommendation.results[0], exposure),
    );
  }
}

function selectMode(conversation) {
  viewEpoch += 1;
  if (!conversation && chatBusy) clearChat();
  chat.hidden = !conversation;
  byId("recommendations").hidden = conversation;
  results.hidden = true;
  startOperation("Sessão ativa.");
  syncChatControls();
  if (conversation) (chatBusy ? byId("open-form") : chatInput).focus();
  else byId("area").focus();
}

byId("open-chat").addEventListener("click", () => selectMode(true));
byId("open-form").addEventListener("click", () => selectMode(false));

function chatFailed(error) {
  if (error.code === 404 || error.detail === "Conversation revision conflict") {
    clearChat();
    reportError("A conversa anterior não pode continuar nesta revisão. Envie uma mensagem para começar outra.");
  } else if (error.code === 409) {
    reportError("A conversa precisa ser reiniciada. Use “Reiniciar conversa”.");
  } else if (error.detail === "Conversation capacity exceeded") {
    reportError("Há conversas demais abertas. Encerre uma conversa ainda aberta ou aguarde a expiração.");
  } else if (error.code === 429) {
    const seconds = Number(error.retryAfter) || 60;
    chatRetryAt = Date.now() + seconds * 1000;
    reportError(`Limite de consultas atingido. Aguarde ${seconds} segundos.`);
  } else {
    requestFailed(error);
  }
}

async function chatOperation(action, message = null) {
  if (chatBusy || chat.hidden || !csrfToken || (action === "reset" && !chatReference)) return;
  if (Date.now() < chatRetryAt) {
    reportError(`Aguarde ${Math.ceil((chatRetryAt - Date.now()) / 1000)} segundos para tentar novamente.`);
    return;
  }
  const epoch = viewEpoch;
  chatBusy = true;
  syncChatControls();
  startOperation(action === "reset" ? "Reiniciando conversa." : "Enviando mensagem.");
  byId("chat-results").replaceChildren();
  if (message !== null) {
    chatLine("Você", message);
    chatInput.value = "";
  }
  try {
    const body = {
      action, message, conversation_id: null, revision: null, ...chatReference,
    };
    const response = await request("/api/conversations", JSON.stringify(body), csrfToken, true);
    if (epoch !== viewEpoch) return;
    if (action === "reset") clearChat();
    else renderChat(response.data, response.exposure);
    status.textContent = action === "reset" ? "Conversa reiniciada." : "Sessão ativa.";
  } catch (error) {
    if (epoch === viewEpoch) chatFailed(error);
  } finally {
    chatBusy = false;
    syncChatControls();
    const active = document.activeElement;
    if (epoch === viewEpoch && !chat.hidden &&
        (active === document.body || byId("chat-fields").contains(active))) {
      (byId("chat-results-title") ?? chatInput).focus();
    }
  }
}

byId("chat-form").addEventListener("submit", (event) => {
  event.preventDefault();
  const message = chatInput.value.trim();
  if (message) void chatOperation("send", message);
});
byId("chat-reset").addEventListener("click", () => void chatOperation("reset"));

recoverSession();
