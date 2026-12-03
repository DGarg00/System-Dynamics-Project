const $ = id => document.getElementById(id);
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({
  "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"
}[c]));

async function apiError(response) {
  try {
    const data = await response.json();
    return data.detail || "The request could not be completed.";
  } catch {
    return "The request could not be completed.";
  }
}

let cachedSummary = null;

async function refresh() {
  const response = await fetch("/api/admin/summary");
  if (!response.ok) {
    $("hospitals").textContent = "Researcher authentication required. Refresh and enter credentials.";
    return;
  }
  const data = await response.json();
  cachedSummary = data;
  $("hospitals").innerHTML = data.hospitals.map(h => `
    <div class="item">
      <b>${esc(h.name)}</b> · ${esc(h.district)}, ${esc(h.state)}
      <span class="pill">${esc(h.status)}</span>
      <div class="actions">
        ${h.status === "pending" ? `<button onclick="decide(${h.id},'approve')">Approve</button><button onclick="decide(${h.id},'reject')">Reject</button>` : ""}
        ${h.status === "approved" ? `<button onclick="window.open('/api/admin/hospital/${h.id}/qr','_blank')">QR code</button>` : ""}
        <button class="danger" onclick="deleteHospital(${h.id})">Delete</button>
      </div>
    </div>`).join("") || "No hospitals yet.";

  $("programmes").innerHTML = data.programmes.map(p => `
    <div class="item"><b>${esc(p.name)}</b>
    <span class="pill">${esc(p.level)} · ${esc(p.status)}</span></div>`).join("");

  const stakeholderSelect = $("responseStakeholder");
  const oldStakeholder = stakeholderSelect.value;
  const stakeholders = [...new Set(data.responses.map(r => r.stakeholder))].sort();
  stakeholderSelect.innerHTML = '<option value="">All stakeholders</option>' + stakeholders.map(v => `<option value="${esc(v)}">${esc(v)}</option>`).join("");
  stakeholderSelect.value = stakeholders.includes(oldStakeholder) ? oldStakeholder : "";

  const hospitalSelect = $("responseHospital");
  const oldHospital = hospitalSelect.value;
  const hospitalOptions = [...new Map(data.responses.map(r => [String(r.hospital_id), {id:r.hospital_id,name:r.hospital}])).values()];
  hospitalSelect.innerHTML = '<option value="">All hospitals</option>' + hospitalOptions.map(h => `<option value="${h.id}">${esc(h.name)}</option>`).join("");
  hospitalSelect.value = hospitalOptions.some(h => String(h.id) === oldHospital) ? oldHospital : "";
  refreshResponses();
}

function refreshResponses() {
  if (!cachedSummary) return;
  const stakeholder = $("responseStakeholder").value;
  const hospital = $("responseHospital").value;
  const rows = cachedSummary.responses.filter(r => (!stakeholder || r.stakeholder === stakeholder) && (!hospital || String(r.hospital_id) === hospital));
  $("responses").innerHTML = rows.length ? `
    <div class="scroll"><table>
      <tr><th>ID</th><th>Facility</th><th>Role</th><th>Programmes</th><th>Other scheme</th><th>Mode</th><th>Language</th><th>Date</th><th>Answers</th><th>Action</th></tr>
      ${rows.map(x => `<tr><td>${esc(x.id)}</td><td>${esc(x.hospital)}</td><td>${esc(x.stakeholder)}</td><td>${esc(x.programme_codes)}</td><td>${esc(x.other_programme)}</td><td>${esc(x.survey_mode)}</td><td>${esc(x.language)}</td><td>${esc(x.created_at)}</td><td>${esc(x.answers_json)}</td><td><button class="danger small" onclick="deleteResponse(${x.id})">Delete</button></td></tr>`).join("")}
    </table></div><p class="muted">Showing ${rows.length} of ${cachedSummary.responses.length} response(s).</p>` : "No responses match this filter.";
}

function downloadResponses() {
  const params = new URLSearchParams();
  if ($("responseStakeholder").value) params.set("stakeholder", $("responseStakeholder").value);
  if ($("responseHospital").value) params.set("hospital_id", $("responseHospital").value);
  window.location.href = "/api/admin/responses.csv" + (params.size ? "?" + params.toString() : "");
}

async function decide(id, decision) {
  const response = await fetch(`/api/admin/hospital/${id}/${decision}`, {method:"POST"});
  if (!response.ok) { alert(await apiError(response)); return; }
  await refresh();
}

async function addHospital() {
  const button = document.querySelector(".adminform button");
  const message = $("msg");
  if (button.disabled) return;
  const payload = {name:$("name").value.trim(), district:$("district").value.trim(), state:$("state").value.trim()};
  if (!payload.name || !payload.district || !payload.state) {
    message.textContent = "Please complete all fields.";
    return;
  }
  button.disabled = true;
  button.textContent = "Adding…";
  message.textContent = "";
  try {
    const response = await fetch("/api/admin/hospital", {
      method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(payload)
    });
    if (!response.ok) {
      message.textContent = await apiError(response);
      return;
    }
    message.textContent = "Hospital added successfully.";
    $("name").value = $("district").value = $("state").value = "";
    await refresh();
  } catch {
    message.textContent = "Network error. Please try again.";
  } finally {
    button.disabled = false;
    button.textContent = "Add approved hospital";
  }
}

async function deleteHospital(id) {
  const hospital = document.querySelector(`[onclick="deleteHospital(${id})"]`)?.closest(".item");
  const name = hospital?.querySelector("b")?.textContent || "this hospital";
  if (!confirm(`Remove "${name}" from the hospital registry? Existing survey responses will be retained.`)) return;
  const response = await fetch(`/api/admin/hospital/${id}`, {method:"DELETE"});
  if (!response.ok) { alert(await apiError(response)); return; }
  $("msg").textContent = "Hospital removed. Existing survey responses have been retained.";
  await refresh();
}
refresh();

async function deleteResponse(id) {
  if (!confirm(`Permanently delete response #${id}? This cannot be undone.`)) return;
  const response = await fetch(`/api/admin/response/${id}`, {method:"DELETE"});
  if (!response.ok) { alert(await apiError(response)); return; }
  await refresh();
}

async function deleteAllResponses() {
  const count = cachedSummary?.responses?.length || 0;
  if (!count) { alert("There are no submitted responses to delete."); return; }
  const confirmation = prompt(`This will permanently delete ALL ${count} submitted response(s). Hospital records will remain. Type DELETE ALL to continue.`);
  if (confirmation !== "DELETE ALL") return;
  const response = await fetch("/api/admin/responses", {method:"DELETE"});
  if (!response.ok) { alert(await apiError(response)); return; }
  alert((await response.json()).message);
  await refresh();
}
