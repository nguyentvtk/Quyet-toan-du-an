/* Giao diện quyết toán: nhập liệu theo quyền, cảnh báo, đính kèm, nhật ký, kết xuất in. */
"use strict";

const S = { token: null, me: null, meta: null, projects: [], pid: null, detail: null, tab: null, draft: null, logs: null };
const $app = document.getElementById("app");
const $user = document.getElementById("userbox");

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = (v) => Number(v || 0).toLocaleString("vi-VN");
const SEV_LABEL = { error: "Lỗi", warning: "Cảnh báo", info: "Lưu ý" };

async function api(method, path, body, extra = {}) {
  const headers = Object.assign({}, extra.headers || {});
  if (S.token) headers["Authorization"] = "Bearer " + S.token;
  let payload;
  if (extra.raw !== undefined) {
    payload = extra.raw;
  } else if (body !== undefined) {
    headers["Content-Type"] = "application/json";
    payload = JSON.stringify(body);
  }
  const res = await fetch(path, { method, headers, body: payload });
  if (extra.blob) {
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || "Lỗi tải tệp");
    return res.blob();
  }
  if (extra.text) {
    if (!res.ok) throw new Error((await res.json().catch(() => ({}))).error || "Lỗi");
    return res.text();
  }
  const data = await res.json().catch(() => ({}));
  if (res.status === 401 && S.token) { logout(true); throw new Error(data.error || "Phiên đăng nhập hết hạn"); }
  if (!res.ok) {
    const err = new Error(data.error || "Lỗi " + res.status);
    err.detail = data.detail;
    throw err;
  }
  return data;
}

function flash(msg, kind = "ok") {
  const box = document.getElementById("flash");
  if (!box) return alert(msg);
  box.innerHTML = `<div class="msg ${kind === "err" ? "err" : kind === "warn" ? "warn" : "ok"}">${esc(msg)}</div>`;
  setTimeout(() => { if (box) box.innerHTML = ""; }, 6000);
}

/* ---------------------------------------------------------------- đăng nhập */
function renderLogin(message) {
  $user.innerHTML = "";
  $app.innerHTML = `
    <div class="card login">
      <h2>Đăng nhập</h2>
      <div id="flash"></div>
      ${message ? `<div class="msg err">${esc(message)}</div>` : ""}
      <div style="margin-bottom:10px"><label>Tên đăng nhập</label><input id="lg-user" autocomplete="username"></div>
      <div style="margin-bottom:12px"><label>Mật khẩu</label><input id="lg-pass" type="password" autocomplete="current-password"></div>
      <button id="lg-btn" style="width:100%">Đăng nhập</button>
      <p class="muted" style="font-size:12px;margin-top:10px">Tài khoản do quản trị cấp. Sau khi đăng nhập, bấm "Đổi mật khẩu" để đặt mật khẩu riêng.</p>
    </div>`;
  const go = async () => {
    try {
      const r = await api("POST", "/api/login", { username: document.getElementById("lg-user").value, password: document.getElementById("lg-pass").value });
      S.token = r.token;
      localStorage.setItem("qt_token", r.token);
      S.me = r.user;
      await start();
    } catch (e) { renderLogin(e.message); }
  };
  document.getElementById("lg-btn").onclick = go;
  document.getElementById("lg-pass").onkeydown = (e) => { if (e.key === "Enter") go(); };
}

async function logout(silent) {
  try { if (S.token && !silent) await api("POST", "/api/logout", {}); } catch (_) { /* bỏ qua */ }
  S.token = null; S.me = null; localStorage.removeItem("qt_token");
  renderLogin(silent ? "Phiên đăng nhập đã hết hạn" : "");
}

async function openUsersDialog() {
  if (document.getElementById("us-overlay")) return;
  const ov = document.createElement("div");
  ov.id = "us-overlay";
  ov.className = "overlay";
  ov.innerHTML = `<div class="card dialog wide" role="dialog" aria-modal="true" aria-labelledby="us-title"></div>`;
  document.body.appendChild(ov);
  const box = ov.firstElementChild;
  const close = () => ov.remove();
  ov.onclick = (e) => { if (e.target === ov) close(); };

  const showList = async (okMsg) => {
    ov.onkeydown = (e) => { if (e.key === "Escape") close(); };
    box.innerHTML = `<h2 id="us-title">Người dùng</h2><p class="muted">Đang tải…</p>`;
    let users;
    try { users = (await api("GET", "/api/users")).users; }
    catch (e) {
      box.innerHTML = `<h2 id="us-title">Người dùng</h2><div class="msg err">${esc(e.message)}</div>
        <div class="actions" style="justify-content:flex-end"><button id="us-close">Đóng</button></div>`;
      document.getElementById("us-close").onclick = close;
      return;
    }
    box.innerHTML = `<h2 id="us-title">Người dùng</h2>
      ${okMsg ? `<div class="msg ok">${esc(okMsg)}</div>` : ""}
      <div class="tbl-wrap"><table class="g"><thead><tr><th>Tài khoản</th><th>Họ tên</th><th>Vai trò</th><th></th></tr></thead><tbody>
      ${users.map((x) => `<tr><td>${esc(x.username)}${x.active ? "" : ` <span class="muted">(đã khóa)</span>`}</td><td>${esc(x.full_name)}</td><td>${esc(x.role_label)}</td>
        <td><button class="ghost sm" data-edit="${x.id}">Sửa</button>
          ${x.username === S.me.username ? `<span class="muted">Tài khoản của bạn</span>` : `<button class="ghost sm" data-uid="${x.id}">Đặt lại mật khẩu</button>
          <button class="ghost sm" data-lock="${x.id}">${x.active ? "Khóa" : "Mở khóa"}</button>
          <button class="ghost sm" data-del="${x.id}">Xóa</button>`}</td></tr>`).join("")}
      </tbody></table></div>
      <div class="actions" style="justify-content:space-between;margin-top:12px">
        <span><button class="ghost" id="us-add">+ Tạo tài khoản</button>
        <button class="ghost" id="us-logs">Nhật ký tài khoản</button></span><button id="us-close">Đóng</button></div>`;
    document.getElementById("us-close").onclick = close;
    document.getElementById("us-logs").onclick = () => showLogs();
    document.getElementById("us-add").onclick = showCreate;
    box.querySelectorAll("button[data-del]").forEach((b) => {
      b.onclick = () => showDelete(users.find((x) => String(x.id) === b.dataset.del));
    });
    box.querySelectorAll("button[data-edit]").forEach((b) => {
      b.onclick = () => showEdit(users.find((x) => String(x.id) === b.dataset.edit));
    });
    box.querySelectorAll("button[data-lock]").forEach((b) => {
      b.onclick = async () => {
        const t = users.find((x) => String(x.id) === b.dataset.lock);
        if (t.active && !confirm(`Khóa tài khoản ${t.username}? Người này sẽ bị đăng xuất và không đăng nhập được cho đến khi mở khóa.`)) return;
        b.disabled = true;
        try {
          await api("POST", `/api/users/${t.id}/active`, { active: !t.active });
          await showList(t.active ? `Đã khóa tài khoản ${t.username}.` : `Đã mở khóa tài khoản ${t.username}.`);
        } catch (e) { b.disabled = false; alert(e.message); }
      };
    });
    box.querySelectorAll("button[data-uid]").forEach((b) => {
      b.onclick = () => showReset(users.find((x) => String(x.id) === b.dataset.uid));
    });
  };

  const showDelete = (t) => {
    box.innerHTML = `<h2 id="us-title">Xóa tài khoản</h2>
      <p>Xóa vĩnh viễn tài khoản <b>${esc(t.username)}</b> (${esc(t.full_name)}, ${esc(t.role_label)})?</p>
      <div class="msg warn">Không hoàn tác được. Người này bị đăng xuất ngay và không đăng nhập được nữa.
        Số liệu và nhật ký họ đã nhập vẫn giữ nguyên, ghi theo tên đăng nhập <b>${esc(t.username)}</b>.
        Nếu chỉ muốn tạm ngừng, hãy dùng Khóa.</div>
      <div id="us-msg"></div>
      <div style="margin-bottom:12px"><label for="dl-admin">Mật khẩu của bạn (để xác nhận)</label><input id="dl-admin" type="password" autocomplete="current-password"></div>
      <div class="actions" style="justify-content:flex-end">
        <button class="ghost" id="us-back">Quay lại</button>
        <button id="us-save">Xóa tài khoản</button>
      </div>`;
    const msg = (m) => { document.getElementById("us-msg").innerHTML = `<div class="msg err">${esc(m)}</div>`; };
    const save = async () => {
      const adminPw = document.getElementById("dl-admin").value;
      if (!adminPw) return msg("Nhập mật khẩu của bạn để xác nhận");
      const btn = document.getElementById("us-save");
      btn.disabled = true;
      try {
        await api("POST", `/api/users/${t.id}/delete`, { admin_password: adminPw });
        await showList(`Đã xóa tài khoản ${t.username}.`);
      } catch (e) { btn.disabled = false; msg(e.message); }
    };
    document.getElementById("us-back").onclick = () => showList();
    document.getElementById("us-save").onclick = save;
    ov.onkeydown = (e) => { if (e.key === "Escape") close(); else if (e.key === "Enter") save(); };
    document.getElementById("dl-admin").focus();
  };

  const showEdit = (t) => {
    const self = t.username === S.me.username;
    box.innerHTML = `<h2 id="us-title">Sửa tài khoản</h2>
      <p>Tài khoản <b>${esc(t.username)}</b>. Tên đăng nhập không đổi được.</p>
      <div id="us-msg"></div>
      <div style="margin-bottom:10px"><label for="ed-name">Họ tên</label><input id="ed-name" autocomplete="off" value="${esc(t.full_name)}"></div>
      <div style="margin-bottom:10px"><label for="ed-role">Vai trò${self ? " (không tự đổi vai trò của mình)" : ""}</label><select id="ed-role" ${self ? "disabled" : ""}>
        ${Object.entries(S.meta.roles).map(([k, v]) => `<option value="${esc(k)}" ${k === t.role ? "selected" : ""}>${esc(v)}</option>`).join("")}</select></div>
      <div id="ed-admin-wrap" style="margin-bottom:12px;display:none"><label for="ed-admin">Mật khẩu của bạn (để xác nhận đổi vai trò)</label><input id="ed-admin" type="password" autocomplete="current-password">
        <p class="muted" style="font-size:12px;margin:6px 0 0">Vai trò mới có hiệu lực ngay, kể cả khi người này đang đăng nhập.</p></div>
      <div class="actions" style="justify-content:flex-end">
        <button class="ghost" id="us-back">Quay lại</button>
        <button id="us-save">Lưu</button>
      </div>`;
    const val = (id) => document.getElementById(id).value;
    const msg = (m) => { document.getElementById("us-msg").innerHTML = `<div class="msg err">${esc(m)}</div>`; box.scrollTop = 0; };
    const roleChanged = () => val("ed-role") !== t.role;
    document.getElementById("ed-role").onchange = () => {
      document.getElementById("ed-admin-wrap").style.display = roleChanged() ? "" : "none";
    };
    const save = async () => {
      const full_name = val("ed-name").trim();
      if (!full_name) return msg("Nhập họ tên");
      if (!roleChanged() && full_name === t.full_name) return showList();
      if (roleChanged() && !val("ed-admin")) return msg("Nhập mật khẩu của bạn để xác nhận đổi vai trò");
      const btn = document.getElementById("us-save");
      btn.disabled = true;
      try {
        await api("POST", `/api/users/${t.id}/profile`, { full_name, role: val("ed-role"), admin_password: val("ed-admin") });
        if (self) {
          S.me.full_name = full_name;
          const nm = document.querySelector("#userbox span");
          if (nm) nm.innerHTML = `${esc(S.me.full_name)} · <b>${esc(S.me.role_label)}</b>`;
        }
        await showList(`Đã cập nhật tài khoản ${t.username}.`);
      } catch (e) { btn.disabled = false; msg(e.message); }
    };
    document.getElementById("us-back").onclick = () => showList();
    document.getElementById("us-save").onclick = save;
    ov.onkeydown = (e) => { if (e.key === "Escape") close(); else if (e.key === "Enter" && e.target.tagName !== "SELECT") save(); };
    document.getElementById("ed-name").focus();
  };

  const showCreate = () => {
    box.innerHTML = `<h2 id="us-title">Tạo tài khoản</h2>
      <div id="us-msg"></div>
      <div style="margin-bottom:10px"><label for="nu-user">Tên đăng nhập (chữ thường không dấu, số, 3-32 ký tự)</label><input id="nu-user" autocomplete="off" autocapitalize="none" spellcheck="false"></div>
      <div style="margin-bottom:10px"><label for="nu-name">Họ tên</label><input id="nu-name" autocomplete="off"></div>
      <div style="margin-bottom:10px"><label for="nu-role">Vai trò</label><select id="nu-role"><option value="">-- chọn vai trò --</option>
        ${Object.entries(S.meta.roles).map(([k, v]) => `<option value="${esc(k)}">${esc(v)}</option>`).join("")}</select></div>
      <div style="margin-bottom:10px"><label for="nu-pass">Mật khẩu ban đầu (ít nhất 8 ký tự)</label><input id="nu-pass" type="password" autocomplete="new-password"></div>
      <div style="margin-bottom:10px"><label for="nu-pass2">Nhập lại mật khẩu ban đầu</label><input id="nu-pass2" type="password" autocomplete="new-password"></div>
      <div style="margin-bottom:12px"><label for="nu-admin">Mật khẩu của bạn (để xác nhận)</label><input id="nu-admin" type="password" autocomplete="current-password"></div>
      <div class="actions" style="justify-content:flex-end">
        <button class="ghost" id="us-back">Quay lại</button>
        <button id="us-save">Tạo tài khoản</button>
      </div>`;
    const val = (id) => document.getElementById(id).value;
    const msg = (m) => { document.getElementById("us-msg").innerHTML = `<div class="msg err">${esc(m)}</div>`; box.scrollTop = 0; };
    const save = async () => {
      const username = val("nu-user").trim().toLowerCase();
      if (!/^[a-z0-9][a-z0-9_.]{2,31}$/.test(username)) return msg("Tên đăng nhập gồm 3-32 ký tự: chữ thường không dấu, số, dấu chấm hoặc gạch dưới");
      if (!val("nu-name").trim()) return msg("Nhập họ tên");
      if (!val("nu-role")) return msg("Chọn vai trò");
      if (val("nu-pass").length < 8) return msg("Mật khẩu phải có ít nhất 8 ký tự");
      if (val("nu-pass") !== val("nu-pass2")) return msg("Hai lần nhập mật khẩu không khớp");
      if (!val("nu-admin")) return msg("Nhập mật khẩu của bạn để xác nhận");
      const btn = document.getElementById("us-save");
      btn.disabled = true;
      try {
        await api("POST", "/api/users", { username, full_name: val("nu-name").trim(), role: val("nu-role"), password: val("nu-pass"), admin_password: val("nu-admin") });
        await showList(`Đã tạo tài khoản ${username}. Hãy báo mật khẩu ban đầu cho người dùng và nhắc họ tự đổi lại.`);
      } catch (e) { btn.disabled = false; msg(e.message); }
    };
    document.getElementById("us-back").onclick = () => showList();
    document.getElementById("us-save").onclick = save;
    ov.onkeydown = (e) => { if (e.key === "Escape") close(); else if (e.key === "Enter" && e.target.tagName !== "SELECT") save(); };
    document.getElementById("nu-user").focus();
  };

  const ACC_ACT = { DOI_MAT_KHAU: "Tự đổi mật khẩu", DAT_LAI_MAT_KHAU: "Quản trị đặt lại mật khẩu",
    TAO_TAI_KHOAN: "Tạo tài khoản", SUA_TAI_KHOAN: "Sửa tài khoản", KHOA_TAI_KHOAN: "Khóa tài khoản", MO_KHOA_TAI_KHOAN: "Mở khóa tài khoản", XOA_TAI_KHOAN: "Xóa tài khoản", XUAT_NHAT_KY: "Xuất nhật ký ra Excel",
    DANG_NHAP: "Đăng nhập", DANG_NHAP_THAT_BAI: "Đăng nhập thất bại", DANG_XUAT: "Đăng xuất" };
  const LOG_KINDS = [["manage", "Quản lý tài khoản"], ["login", "Đăng nhập"], ["", "Tất cả"]];
  const NOTE_ACTS = ["TAO_TAI_KHOAN", "SUA_TAI_KHOAN", "XOA_TAI_KHOAN", "XUAT_NHAT_KY", "DANG_NHAP", "DANG_NHAP_THAT_BAI", "DANG_XUAT"];
  const showLogs = async (kind = "manage") => {
    const tabs = `<div class="actions" style="margin-bottom:10px">${LOG_KINDS.map(([k, label]) =>
      `<button class="${k === kind ? "" : "ghost"} sm" data-kind="${k}" aria-pressed="${k === kind}">${label}</button>`).join("")}</div>`;
    box.innerHTML = `<h2 id="us-title">Nhật ký tài khoản</h2>${tabs}<p class="muted">Đang tải…</p>`;
    let body;
    try {
      const logs = (await api("GET", "/api/users/logs" + (kind ? "?kind=" + kind : ""))).logs;
      body = logs.length
        ? `<div class="tbl-wrap"><table class="g"><thead><tr><th>Thời điểm</th><th>Người thực hiện</th><th>Thao tác</th><th>Tài khoản</th><th>Chi tiết</th></tr></thead><tbody>
          ${logs.map((l) => `<tr><td>${esc(l.ts)}</td><td>${esc(l.username)}</td><td>${esc(ACC_ACT[l.action] || l.action)}</td><td>${esc(l.target || "")}</td><td>${esc(NOTE_ACTS.includes(l.action) ? l.note || "" : "")}</td></tr>`).join("")}
          </tbody></table></div><p class="muted" style="font-size:12px">Hiện tối đa 200 dòng gần nhất. Nhật ký không lưu mật khẩu.</p>`
        : `<p class="muted">Chưa có dòng nhật ký nào trong mục này.</p>`;
    } catch (e) { body = `<div class="msg err">${esc(e.message)}</div>`; }
    box.innerHTML = `<h2 id="us-title">Nhật ký tài khoản</h2>${tabs}${body}
      <div class="actions" style="justify-content:space-between;margin-top:12px">
        <span><button class="ghost" id="us-back">Quay lại</button>
        <button class="ghost" id="us-xlsx">Tải Excel</button></span><button id="us-close">Đóng</button></div>`;
    document.getElementById("us-xlsx").onclick = async (ev) => {
      const btn = ev.currentTarget;
      btn.disabled = true;
      try {
        const blob = await api("GET", "/api/users/logs/export" + (kind ? "?kind=" + kind : ""), undefined, { blob: true });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `NhatKyTaiKhoan_${kind || "tat_ca"}_${new Date().toLocaleDateString("sv-SE")}.xlsx`;
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 4000);
      } catch (e) { alert(e.message); }
      btn.disabled = false;
    };
    box.querySelectorAll("button[data-kind]").forEach((b) => { b.onclick = () => showLogs(b.dataset.kind); });
    document.getElementById("us-back").onclick = () => showList();
    document.getElementById("us-close").onclick = close;
  };

  const showReset = (t) => {
    box.innerHTML = `<h2 id="us-title">Đặt lại mật khẩu</h2>
      <p>Tài khoản <b>${esc(t.username)}</b> (${esc(t.full_name)}, ${esc(t.role_label)}). Người này sẽ bị đăng xuất khỏi mọi thiết bị.</p>
      <div id="us-msg"></div>
      <div style="margin-bottom:10px"><label for="us-new">Mật khẩu mới (ít nhất 8 ký tự)</label><input id="us-new" type="password" autocomplete="new-password"></div>
      <div style="margin-bottom:10px"><label for="us-new2">Nhập lại mật khẩu mới</label><input id="us-new2" type="password" autocomplete="new-password"></div>
      <div style="margin-bottom:12px"><label for="us-admin">Mật khẩu của bạn (để xác nhận)</label><input id="us-admin" type="password" autocomplete="current-password"></div>
      <div class="actions" style="justify-content:flex-end">
        <button class="ghost" id="us-back">Quay lại</button>
        <button id="us-save">Đặt lại mật khẩu</button>
      </div>`;
    const msg = (m) => { document.getElementById("us-msg").innerHTML = `<div class="msg err">${esc(m)}</div>`; };
    const save = async () => {
      const nw = document.getElementById("us-new").value;
      const adminPw = document.getElementById("us-admin").value;
      if (nw.length < 8) return msg("Mật khẩu mới phải có ít nhất 8 ký tự");
      if (nw !== document.getElementById("us-new2").value) return msg("Hai lần nhập mật khẩu mới không khớp");
      if (!adminPw) return msg("Nhập mật khẩu của bạn để xác nhận");
      const btn = document.getElementById("us-save");
      btn.disabled = true;
      try {
        await api("POST", `/api/users/${t.id}/password`, { new: nw, admin_password: adminPw });
        await showList(`Đã đặt lại mật khẩu cho ${t.username}. Hãy báo mật khẩu mới cho người dùng và nhắc họ tự đổi lại.`);
      } catch (e) { btn.disabled = false; msg(e.message); }
    };
    document.getElementById("us-back").onclick = () => showList();
    document.getElementById("us-save").onclick = save;
    ov.onkeydown = (e) => { if (e.key === "Escape") close(); else if (e.key === "Enter") save(); };
    document.getElementById("us-new").focus();
  };

  await showList();
}

function openPasswordDialog() {
  if (document.getElementById("pw-overlay")) return;
  const ov = document.createElement("div");
  ov.id = "pw-overlay";
  ov.className = "overlay";
  ov.innerHTML = `
    <div class="card dialog" role="dialog" aria-modal="true" aria-labelledby="pw-title">
      <h2 id="pw-title">Đổi mật khẩu</h2>
      <div id="pw-msg"></div>
      <div style="margin-bottom:10px"><label for="pw-old">Mật khẩu hiện tại</label><input id="pw-old" type="password" autocomplete="current-password"></div>
      <div style="margin-bottom:10px"><label for="pw-new">Mật khẩu mới (ít nhất 8 ký tự)</label><input id="pw-new" type="password" autocomplete="new-password"></div>
      <div style="margin-bottom:12px"><label for="pw-new2">Nhập lại mật khẩu mới</label><input id="pw-new2" type="password" autocomplete="new-password"></div>
      <div class="actions" style="justify-content:flex-end">
        <button class="ghost" id="pw-cancel">Hủy</button>
        <button id="pw-save">Lưu mật khẩu</button>
      </div>
    </div>`;
  document.body.appendChild(ov);
  const close = () => ov.remove();
  const msg = (t) => { document.getElementById("pw-msg").innerHTML = `<div class="msg err">${esc(t)}</div>`; };
  const save = async () => {
    const old = document.getElementById("pw-old").value;
    const nw = document.getElementById("pw-new").value;
    if (!old) return msg("Nhập mật khẩu hiện tại");
    if (nw.length < 8) return msg("Mật khẩu mới phải có ít nhất 8 ký tự");
    if (nw !== document.getElementById("pw-new2").value) return msg("Hai lần nhập mật khẩu mới không khớp");
    const btn = document.getElementById("pw-save");
    btn.disabled = true;
    try {
      await api("POST", "/api/password", { old, new: nw });
      ov.querySelector(".dialog").innerHTML = `
        <h2 id="pw-title">Đổi mật khẩu</h2>
        <div class="msg ok">Đã đổi mật khẩu. Các phiên đăng nhập khác của bạn đã bị đăng xuất.</div>
        <div class="actions" style="justify-content:flex-end"><button id="pw-done">Đóng</button></div>`;
      const done = document.getElementById("pw-done");
      done.onclick = close;
      ov.onkeydown = (e) => { if (e.key === "Escape" || e.key === "Enter") close(); };
      done.focus();
    } catch (e) { btn.disabled = false; msg(e.message); }
  };
  document.getElementById("pw-cancel").onclick = close;
  document.getElementById("pw-save").onclick = save;
  ov.onclick = (e) => { if (e.target === ov) close(); };
  ov.onkeydown = (e) => { if (e.key === "Escape") close(); else if (e.key === "Enter") save(); };
  document.getElementById("pw-old").focus();
}

async function start() {
  S.meta = await api("GET", "/api/meta");
  const me = await api("GET", "/api/me");
  S.me = me.user;
  $user.innerHTML = `<span>${esc(S.me.full_name)} · <b>${esc(S.me.role_label)}</b></span>
    ${S.me.role === "admin" ? `<button class="ghost sm" id="btn-users">Người dùng</button>` : ""}
    <button class="ghost sm" id="btn-pass">Đổi mật khẩu</button>
    <button class="ghost sm" id="btn-logout">Thoát</button>`;
  document.getElementById("btn-logout").onclick = () => logout(false);
  document.getElementById("btn-pass").onclick = openPasswordDialog;
  const bu = document.getElementById("btn-users");
  if (bu) bu.onclick = openUsersDialog;
  await loadProjects();
  renderShell();
}

/* ---------------------------------------------------------------- khung chính */
async function loadProjects() {
  S.projects = (await api("GET", "/api/projects")).projects;
}

function badgeHtml(counts) {
  if (!counts) return "";
  let h = "";
  if (counts.error) h += `<span class="badge b-error" title="Lỗi">${counts.error}</span> `;
  if (counts.warning) h += `<span class="badge b-warning" title="Cảnh báo">${counts.warning}</span> `;
  if (!counts.error && !counts.warning) h += `<span class="chip">Đủ số liệu</span>`;
  return h;
}

function renderShell() {
  const canCreate = ["admin", "ban_qlda"].includes(S.me.role);
  $app.innerHTML = `
    <div class="grid">
      <aside>
        <div class="card">
          <h3 style="margin-top:0">Dự án</h3>
          <div id="proj-list"></div>
          ${canCreate ? `<details style="margin-top:10px"><summary>+ Tạo dự án mới</summary>
            <div style="margin-top:8px"><label>Tên dự án</label><input id="np-name"></div>
            <div style="margin:6px 0"><label>Mã dự án</label><input id="np-code"></div>
            <button id="np-btn" class="sm">Tạo</button></details>` : ""}
        </div>
      </aside>
      <section id="detail"><div class="card muted">Chọn một dự án bên trái.</div></section>
    </div>`;
  renderProjectList();
  if (canCreate) {
    document.getElementById("np-btn").onclick = async () => {
      const name = document.getElementById("np-name").value.trim();
      if (!name) return flash("Nhập tên dự án", "err");
      try {
        const d = await api("POST", "/api/projects", { ten_du_an: name, ma_du_an: document.getElementById("np-code").value.trim() });
        await loadProjects(); S.pid = d.project.id; S.detail = d; S.tab = "thong_tin";
        renderShell(); showDetail();
      } catch (e) { alert(e.message); }
    };
  }
  if (S.pid) showDetail();
}

function renderProjectList() {
  const box = document.getElementById("proj-list");
  if (!box) return;
  if (!S.projects.length) { box.innerHTML = `<p class="muted">Chưa có dự án.</p>`; return; }
  box.innerHTML = S.projects.map((p) => `
    <div class="proj ${p.id === S.pid ? "active" : ""}" data-pid="${p.id}">
      <div class="t">${esc(p.ten_du_an)}</div>
      <div class="muted" style="font-size:12px">Mã: ${esc(p.ma_du_an || "-")}</div>
      <div style="margin-top:4px"><span class="chip st-${p.status}">${esc(p.status_label)}</span> ${badgeHtml(p.counts)}</div>
    </div>`).join("");
  box.querySelectorAll(".proj").forEach((el) => el.onclick = () => openProject(Number(el.dataset.pid)));
}

async function openProject(pid) {
  S.pid = pid;
  S.tab = S.tab && S.tab !== "" ? S.tab : "thong_tin";
  await refreshDetail();
  renderProjectList();
  showDetail();
}

async function refreshDetail() {
  S.detail = await api("GET", `/api/projects/${S.pid}`);
  S.draft = {};
  for (const code of Object.keys(S.detail.forms)) S.draft[code] = JSON.parse(JSON.stringify(S.detail.forms[code].data));
  await loadProjects();
}

function tabList() {
  const d = S.detail;
  const formTabs = S.meta.forms.map((f) => ({ id: f.code, label: shortLabel(f) }));
  return [...formTabs, { id: "canhbao", label: "Cảnh báo" }, { id: "dinh_kem", label: "Đính kèm" }, { id: "nhat_ky", label: "Nhật ký" }];
}
function shortLabel(f) {
  const m = { thong_tin: "Tờ trình", mau01: "M01", mau02: "M02", mau03: "M03", mau04: "M04", mau05: "M05", mau06: "M06", mau07: "M07" };
  return m[f.code] || f.code;
}

function showDetail() {
  const box = document.getElementById("detail");
  if (!box || !S.detail) return;
  const d = S.detail;
  const p = d.project;
  const actions = d.actions.map((a) => {
    const t = S.meta.transitions[a];
    return `<button class="${a === "tra_lai" || a === "mo_khoa" ? "ghost" : ""}" data-act="${a}">${esc(t.label)}</button>`;
  }).join(" ");
  const tabs = tabList();
  const errs = d.counts.error || 0, warns = d.counts.warning || 0;
  box.innerHTML = `
    <div class="card">
      <div class="actions" style="justify-content:space-between">
        <div>
          <h2 style="margin:0">${esc(p.ten_du_an)}</h2>
          <div class="muted">Mã dự án: ${esc(p.ma_du_an || "-")} · Cập nhật: ${esc(p.updated_at || "")}</div>
          <div style="margin-top:6px"><span class="chip st-${p.status}">${esc(p.status_label)}</span>
            <span class="chip">Lỗi: ${errs}</span> <span class="chip">Cảnh báo: ${warns}</span></div>
        </div>
        <div class="actions">${actions}</div>
      </div>
      <div class="actions" style="margin-top:10px">
        <button class="ghost sm" id="pr-cur">In biểu mẫu đang xem</button>
        <button class="ghost sm" id="pr-all">In toàn bộ hồ sơ (01–07)</button>
        <button class="ghost sm" id="xl-all">Tải Excel toàn bộ hồ sơ</button>
      </div>
      <div id="flash" style="margin-top:6px"></div>
    </div>
    <div class="tabs">${tabs.map((t) => `<div class="tab ${t.id === S.tab ? "active" : ""}" data-tab="${t.id}">${esc(t.label)}${tabBadge(t.id)}</div>`).join("")}</div>
    <div id="tabbody"></div>`;
  box.querySelectorAll(".tab").forEach((el) => el.onclick = () => { S.tab = el.dataset.tab; showDetail(); if (S.tab === "nhat_ky") loadLogs(); });
  box.querySelectorAll("button[data-act]").forEach((el) => el.onclick = () => doTransition(el.dataset.act));
  document.getElementById("pr-cur").onclick = () => openPrint(S.tab.startsWith("mau") || S.tab === "thong_tin" ? S.tab : "all");
  document.getElementById("pr-all").onclick = () => openPrint("all");
  document.getElementById("xl-all").onclick = () => downloadExcel("all");
  renderTab();
}

function tabBadge(id) {
  const d = S.detail;
  if (!d) return "";
  if (id === "canhbao") {
    const n = d.warnings.filter((w) => w.severity !== "info").length;
    return n ? ` <span class="badge b-warning">${n}</span>` : "";
  }
  const n = d.warnings.filter((w) => w.form === id && w.severity !== "info").length;
  return n ? ` <span class="badge b-error">${n}</span>` : "";
}

function renderTab() {
  const body = document.getElementById("tabbody");
  if (!body) return;
  if (S.tab === "canhbao") return renderWarnings(body);
  if (S.tab === "dinh_kem") return renderAttachments(body);
  if (S.tab === "nhat_ky") return renderLogsTab(body);
  return renderForm(S.tab, body);
}

/* ---------------------------------------------------------------- cảnh báo */
function renderWarnings(body) {
  const d = S.detail;
  const ws = d.warnings;
  if (!ws.length) { body.innerHTML = `<div class="card"><div class="msg ok">Không có cảnh báo. Số liệu đã đối chiếu khớp.</div></div>`; return; }
  const order = { error: 0, warning: 1, info: 2 };
  const sorted = [...ws].sort((a, b) => order[a.severity] - order[b.severity]);
  body.innerHTML = `<div class="card"><h3 style="margin-top:0">Kết quả kiểm tra số liệu</h3>
    ${sorted.map((w) => `<div class="warn-item ${w.severity}" data-form="${esc(w.form)}">
      <b>${SEV_LABEL[w.severity]} · ${esc(w.code)}</b> — ${esc(w.message)}
      ${w.form && S.meta.forms.some((f) => f.code === w.form) ? ` <span class="muted">(mở ${esc(w.form)})</span>` : ""}</div>`).join("")}
    <p class="muted" style="font-size:12px">Lỗi (đỏ) phải được sửa trước khi gửi kế toán / khóa hồ sơ. Bấm vào cảnh báo để mở biểu mẫu liên quan.</p></div>`;
  body.querySelectorAll(".warn-item").forEach((el) => el.onclick = () => {
    if (el.dataset.form && S.meta.forms.some((f) => f.code === el.dataset.form)) { S.tab = el.dataset.form; showDetail(); }
    else if (el.dataset.form === "dinh_kem") { S.tab = "dinh_kem"; showDetail(); }
  });
}

/* ---------------------------------------------------------------- biểu mẫu */
function formSchema(code) { return S.meta.forms.find((f) => f.code === code); }

function renderForm(code, body) {
  const fm = formSchema(code);
  const fv = S.detail.forms[code];
  const perm = S.detail.perms[code];
  const draft = S.draft[code];
  const editable = Object.values(perm.fields).some(Boolean) || Object.values(perm.cols).some((c) => Object.values(c).some(Boolean));
  const locked = S.detail.project.status === "khoa";
  const hint = locked ? `<div class="msg warn">Hồ sơ đã khóa, chỉ xem. Quản trị có thể mở khóa.</div>`
    : !editable ? `<div class="msg warn">Vai trò của bạn không nhập liệu được biểu mẫu này${S.detail.project.status !== "nhap" ? " ở trạng thái hiện tại" : ""}. Chỉ được xem.</div>` : "";
  const errs = S.detail.warnings.filter((w) => w.form === code);
  body.innerHTML = `<div class="card">
    <div class="actions" style="justify-content:space-between"><h3 style="margin:0">${esc(fv.title)}</h3>
      <div class="actions"><button class="ghost sm" id="btn-print-form">In biểu này</button>
        <button class="ghost sm" id="btn-xl-form">Excel biểu này</button>
        ${editable && !locked ? `<button id="btn-save">Lưu thay đổi</button>` : ""}</div></div>
    <div id="flash"></div>${hint}
    ${errs.length ? `<div class="msg warn">${errs.map((w) => `• ${esc(SEV_LABEL[w.severity])}: ${esc(w.message)}`).join("<br>")}</div>` : ""}
    <div id="formbody"></div></div>`;
  const fb = document.getElementById("formbody");
  let html = "";
  for (const blk of fm.blocks) {
    if (blk.kind === "fields") {
      html += `<h3>${esc(blk.title || "")}</h3><div class="row">` + blk.fields.map((f) => fieldHtml(f, draft[f.key], perm.fields[f.key] && !locked)).join("") + `</div>`;
    } else if (blk.kind === "table") {
      html += tableHtml(code, blk, draft[blk.key] || [], fv.calc_rows[blk.key] || [], perm, locked);
    } else if (blk.kind === "summary") {
      html += summaryHtml(fv.summary);
    }
  }
  fb.innerHTML = html;
  bindForm(code, fm);
}

function fieldHtml(f, value, enabled) {
  const dis = enabled ? "" : "disabled";
  const id = `f-${f.key}`;
  let input;
  if (f.type === "textarea") input = `<textarea id="${id}" data-field="${f.key}" ${dis}>${esc(value)}</textarea>`;
  else if (f.type === "money") input = `<input id="${id}" type="number" min="0" step="1" data-field="${f.key}" value="${esc(value ?? "")}" ${dis}>`;
  else if (f.type === "date") input = `<input id="${id}" type="date" data-field="${f.key}" value="${esc(value)}" ${dis}>`;
  else input = `<input id="${id}" data-field="${f.key}" value="${esc(value)}" ${dis}>`;
  const span = f.type === "textarea" ? "grid-column: 1 / -1" : "";
  return `<div style="${span}"><label for="${id}">${esc(f.label)}${f.type === "money" && value ? ` <span class="muted">(${money(value)} đ)</span>` : ""}</label>${input}</div>`;
}

function cellInput(col, value, enabled, rowIdx) {
  const dis = enabled ? "" : "disabled";
  const attrs = `data-row="${rowIdx}" data-col="${col.key}" ${dis}`;
  if (col.type === "select") {
    return `<select ${attrs}><option value="">--</option>${(col.options || []).map((o) => `<option value="${esc(o.value)}" ${o.value === value ? "selected" : ""}>${esc(o.label)}</option>`).join("")}</select>`;
  }
  if (col.type === "textarea") return `<textarea ${attrs}>${esc(value)}</textarea>`;
  if (col.type === "money" || col.type === "number") return `<input type="number" min="0" step="1" ${attrs} value="${esc(value ?? "")}">`;
  if (col.type === "date") return `<input type="date" ${attrs} value="${esc(value)}">`;
  return `<input ${attrs} value="${esc(value)}">`;
}

function tableHtml(code, blk, rows, calcRows, perm, locked) {
  const colsPerm = perm.cols[blk.key] || {};
  const canAdd = !blk.fixed && perm.rows_add && !locked;
  const head = blk.columns.map((c) => `<th>${esc(c.label)}</th>`).join("") + (canAdd ? "<th></th>" : "");
  const body = rows.map((r, i) => {
    const cells = blk.columns.map((c) => {
      if (c.calc) {
        const v = (calcRows[i] || {})[c.key];
        return `<td class="calc">${c.type === "money" ? money(v) : esc(v ?? "")}</td>`;
      }
      const en = !locked && !!colsPerm[c.key];
      if (blk.fixed && c.key === "ten") return `<td>${cellInput(c, r[c.key], en, i)}</td>`;
      return `<td class="${c.type === "money" ? "num" : ""}">${cellInput(c, r[c.key], en, i)}</td>`;
    }).join("");
    const del = canAdd ? `<td><button class="ghost sm" data-del="${i}" data-tbl="${blk.key}">✕</button></td>` : "";
    return `<tr>${cells}${del}</tr>`;
  }).join("");
  const addBtn = canAdd ? `<div style="margin-top:6px"><button class="ghost sm" data-add="${blk.key}">+ Thêm dòng</button></div>` : "";
  const cnt = rows.length ? "" : `<p class="muted">Chưa có dòng nào.</p>`;
  return `<h3>${esc(blk.label)}</h3><div class="tbl-wrap"><table class="g"><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>${cnt}${addBtn}`;
}

function summaryHtml(summary) {
  if (!summary || !summary.length) return "";
  return summary.map((tb) => `<h3>${esc(tb.title)}</h3><div class="tbl-wrap"><table class="g summary"><thead><tr>${tb.columns.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead>
    <tbody>${tb.rows.map((r, i) => `<tr class="${tb.total_last && i === tb.rows.length - 1 ? "" : ""}">${r.map((v) => `<td>${typeof v === "number" ? money(v) : esc(v)}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`).join("");
}

function bindForm(code, fm) {
  const draft = S.draft[code];
  document.querySelectorAll("[data-field]").forEach((el) => {
    el.oninput = () => {
      const f = findField(fm, el.dataset.field);
      draft[el.dataset.field] = f.type === "money" ? Number(el.value || 0) : el.value;
    };
  });
  document.querySelectorAll("[data-col]").forEach((el) => {
    const handler = () => {
      const rowIdx = Number(el.dataset.row);
      const tb = fm.blocks.find((b) => b.kind === "table" && b.columns.some((c) => c.key === el.dataset.col));
      const col = tb.columns.find((c) => c.key === el.dataset.col);
      const v = col.type === "money" || col.type === "number" ? Number(el.value || 0) : el.value;
      draft[tb.key][rowIdx][col.key] = v;
    };
    el.oninput = handler;
    el.onchange = handler;
  });
  document.querySelectorAll("[data-add]").forEach((el) => el.onclick = () => {
    const tb = fm.blocks.find((b) => b.key === el.dataset.add);
    const row = {};
    tb.columns.filter((c) => !c.calc).forEach((c) => row[c.key] = c.type === "money" || c.type === "number" ? 0 : "");
    draft[tb.key].push(row);
    renderTab();
  });
  document.querySelectorAll("[data-del]").forEach((el) => el.onclick = () => {
    draft[el.dataset.tbl].splice(Number(el.dataset.del), 1);
    renderTab();
  });
  const btn = document.getElementById("btn-save");
  if (btn) btn.onclick = () => saveForm(code);
  const xl = document.getElementById("btn-xl-form");
  if (xl) xl.onclick = () => downloadExcel(code);
  const pr = document.getElementById("btn-print-form");
  if (pr) pr.onclick = () => openPrint(code);
}

function findField(fm, key) {
  for (const b of fm.blocks) if (b.kind === "fields") { const f = b.fields.find((x) => x.key === key); if (f) return f; }
  return { type: "text" };
}

async function saveForm(code) {
  const btn = document.getElementById("btn-save");
  btn.disabled = true;
  try {
    const d = await api("PUT", `/api/projects/${S.pid}/forms/${code}`, { data: S.draft[code] });
    S.detail = d;
    S.draft = {};
    for (const c of Object.keys(d.forms)) S.draft[c] = JSON.parse(JSON.stringify(d.forms[c].data));
    await loadProjects();
    flash("Đã lưu. Số liệu đã được kiểm tra lại.");
    renderProjectList();
    showDetail();
  } catch (e) {
    btn.disabled = false;
    flash(e.message, "err");
  }
}

/* ---------------------------------------------------------------- chuyển trạng thái */
async function doTransition(action) {
  const t = S.meta.transitions[action];
  let note = "";
  if (t.note) {
    note = prompt(`${t.label}\nNhập lý do:`);
    if (!note) return;
  } else if (!confirm(`Xác nhận: ${t.label}?`)) return;
  try {
    S.detail = await api("POST", `/api/projects/${S.pid}/transition`, { action, note });
    await refreshDetailFromResponse();
    flash("Đã chuyển trạng thái: " + S.detail.project.status_label);
    showDetail();
  } catch (e) {
    let msg = e.message;
    if (e.detail && e.detail.length) msg += "\n" + e.detail.map((x) => "• " + x.message).join("\n");
    alert(msg);
  }
}

async function refreshDetailFromResponse() {
  S.draft = {};
  for (const c of Object.keys(S.detail.forms)) S.draft[c] = JSON.parse(JSON.stringify(S.detail.forms[c].data));
  await loadProjects();
  renderProjectList();
}

/* ---------------------------------------------------------------- đính kèm */
function renderAttachments(body) {
  const d = S.detail;
  const locked = d.project.status === "khoa";
  const types = S.meta.attach_types;
  const req = S.meta.required_attach;
  const have = new Set(d.attachments.map((a) => a.loai));
  const reqHtml = req.map((r) => `<span class="chip" style="${have.has(r) ? "color:#166534;background:#dcfce7" : "color:#92400e;background:#fef3c7"}">${have.has(r) ? "✓" : "✕"} ${esc(types[r])}</span>`).join(" ");
  const forms = S.meta.forms.map((f) => `<option value="${f.code}">${esc(f.title)}</option>`).join("");
  body.innerHTML = `<div class="card">
    <h3 style="margin-top:0">Tài liệu đính kèm</h3>
    <div class="actions" style="margin-bottom:8px">${reqHtml}</div>
    ${locked ? `<div class="msg warn">Hồ sơ đã khóa — không thêm/xóa tài liệu.</div>` : `
    <div class="row" style="align-items:end">
      <div><label>Loại tài liệu</label><select id="at-loai">${Object.entries(types).map(([k, v]) => `<option value="${k}">${esc(v)}</option>`).join("")}</select></div>
      <div><label>Gắn với biểu mẫu</label><select id="at-form"><option value="">— chung cho hồ sơ —</option>${forms}</select></div>
      <div><label>Tệp (tối đa 40MB)</label><input type="file" id="at-file"></div>
      <div><button id="at-up">Tải lên</button></div>
    </div>`}
    <div class="tbl-wrap" style="margin-top:12px"><table class="g"><thead><tr><th>Loại</th><th>Biểu mẫu</th><th>Tên tệp</th><th>Dung lượng</th><th>Người tải</th><th>Thời gian</th><th></th></tr></thead>
    <tbody>${d.attachments.map((a) => `<tr><td>${esc(types[a.loai] || a.loai)}</td><td>${esc(a.form || "chung")}</td>
      <td><a href="#" data-dl="${a.id}" data-name="${esc(a.filename)}">${esc(a.filename)}</a></td><td class="num">${(a.size / 1024).toFixed(0)} KB</td>
      <td>${esc(a.uploaded_by)}</td><td>${esc(a.uploaded_at)}</td>
      <td>${locked ? "" : `<button class="ghost sm" data-rm="${a.id}">Xóa</button>`}</td></tr>`).join("") || `<tr><td colspan="7" class="muted">Chưa có tài liệu.</td></tr>`}</tbody></table></div>
    </div>`;
  const up = document.getElementById("at-up");
  if (up) up.onclick = async () => {
    const file = document.getElementById("at-file").files[0];
    if (!file) return alert("Chọn tệp");
    const loai = document.getElementById("at-loai").value;
    const form = document.getElementById("at-form").value;
    const q = `?loai=${encodeURIComponent(loai)}${form ? "&form=" + form : ""}`;
    try {
      S.detail = await api("POST", `/api/projects/${S.pid}/attachments${q}`, undefined, {
        raw: file, headers: { "X-Filename": encodeURIComponent(file.name), "Content-Type": "application/octet-stream" } });
      await refreshDetailFromResponse();
      flash("Đã tải lên: " + file.name);
      showDetail();
    } catch (e) { alert(e.message); }
  };
  body.querySelectorAll("[data-dl]").forEach((el) => el.onclick = async (ev) => {
    ev.preventDefault();
    const blob = await api("GET", `/api/attachments/${el.dataset.dl}`, undefined, { blob: true });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob); a.download = el.dataset.name; a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  });
  body.querySelectorAll("[data-rm]").forEach((el) => el.onclick = async () => {
    if (!confirm("Xóa tài liệu này?")) return;
    try { S.detail = await api("DELETE", `/api/projects/${S.pid}/attachments/${el.dataset.rm}`); await refreshDetailFromResponse(); showDetail(); }
    catch (e) { alert(e.message); }
  });
}

/* ---------------------------------------------------------------- nhật ký */
async function loadLogs() {
  S.logs = (await api("GET", `/api/projects/${S.pid}/logs?limit=1000`)).logs;
  if (S.tab === "nhat_ky") renderLogsTab(document.getElementById("tabbody"));
}

function renderLogsTab(body) {
  if (!S.logs) { body.innerHTML = `<div class="card muted">Đang tải nhật ký…</div>`; loadLogs(); return; }
  const formTitle = Object.fromEntries(S.meta.forms.map((f) => [f.code, f.title]));
  body.innerHTML = `<div class="card"><h3 style="margin-top:0">Nhật ký cập nhật (${S.logs.length} dòng)</h3>
    <div class="tbl-wrap"><table class="g"><thead><tr><th>Thời gian</th><th>Người thực hiện</th><th>Thao tác</th><th>Biểu mẫu</th><th>Mục</th><th>Trước</th><th>Sau</th><th>Ghi chú</th></tr></thead><tbody>
    ${S.logs.map((l) => `<tr><td>${esc(l.ts)}</td><td>${esc(l.username)}</td><td>${esc(l.action)}</td><td>${esc(formTitle[l.form] || l.form || "")}</td>
      <td>${esc(l.field || "")}</td><td class="num">${esc(l.old_value ?? "")}</td><td class="num">${esc(l.new_value ?? "")}</td><td>${esc(l.note || "")}</td></tr>`).join("")}
    </tbody></table></div></div>`;
}

/* ---------------------------------------------------------------- in / kết xuất */
async function openPrint(code) {
  try {
    const html = await api("GET", `/api/projects/${S.pid}/print?form=${encodeURIComponent(code)}`, undefined, { text: true });
    const w = window.open("", "_blank");
    if (!w) return alert("Trình duyệt chặn cửa sổ mới — hãy cho phép pop-up.");
    w.document.open(); w.document.write(html); w.document.close();
  } catch (e) { alert(e.message); }
}

async function downloadExcel(code) {
  try {
    const blob = await api("GET", `/api/projects/${S.pid}/export?form=${encodeURIComponent(code)}`, undefined, { blob: true });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `QuyetToan_${S.detail.project.ma_du_an || S.pid}_${code}.xlsx`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  } catch (e) { alert(e.message); }
}

/* ---------------------------------------------------------------- khởi động */
(async function init() {
  const saved = localStorage.getItem("qt_token");
  if (!saved) return renderLogin("");
  S.token = saved;
  try {
    await start();
  } catch (e) {
    logout(true);
  }
})();
