/**
 * Riwaazo Leads — Google Apps Script Web App (full updated version)
 *
 * Deploy as Web App: "Execute as: Me", "Who has access: Anyone".
 * Set Script Property SHEET_SECRET to the same value as GitHub secret SHEET_SECRET.
 * Never hardcode secrets in this file.
 *
 * Columns 1-13 are unchanged. Column 14 "Source URL" is appended at the END
 * only if blank; existing rows/columns are never shifted or deleted.
 * Old rows without a Source URL are reported as "not found".
 */

const SHEET_NAME = "Leads";

// Column order MUST match the keys Python sends in main.py -> payload
const HEADERS = [
  "Company Name",
  "Trigger Summary",
  "Package",
  "Contact Name",
  "LinkedIn URL",
  "Website",
  "Email",
  "Phone",
  "WA Link",
  "Subject",
  "Body",
  "DM Copy",
  "Status",
  "Source URL"
];

const FIELD_ORDER = [
  "company_name",
  "trigger_summary",
  "package",
  "contact_name",
  "linkedin_url",
  "website",
  "email",
  "phone",
  "wa_link",
  "subject",
  "body",
  "dm_copy",
  "status",
  "source_url"
];

function getSheet_() {
  const ss = SpreadsheetApp.getActiveSpreadsheet();
  let sh = ss.getSheetByName(SHEET_NAME);
  if (!sh) {
    sh = ss.insertSheet(SHEET_NAME);
  }
  ensureHeaders_(sh);
  return sh;
}

/**
 * Add only missing header text in row 1. Never insert/delete/move columns,
 * never overwrite existing header cells, never add a duplicate header row.
 */
function ensureHeaders_(sh) {
  if (sh.getLastRow() === 0) {
    sh.appendRow(HEADERS);
    sh.setFrozenRows(1);
    return;
  }
  const lastCol = Math.max(sh.getLastColumn(), HEADERS.length);
  const current = sh.getRange(1, 1, 1, lastCol).getValues()[0];
  HEADERS.forEach(function (header, i) {
    if (String(current[i] == null ? "" : current[i]).trim() === "") {
      sh.getRange(1, i + 1).setValue(header);
    }
  });
  sh.setFrozenRows(1);
}

function isAuthorized_(secret) {
  const expected = PropertiesService.getScriptProperties().getProperty("SHEET_SECRET");
  return Boolean(expected && secret && secret === expected);
}

function jsonOutput_(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj))
    .setMimeType(ContentService.MimeType.JSON);
}

function rowToObj_(r) {
  const obj = {};
  FIELD_ORDER.forEach(function (key, i) {
    const value = r[i] == null ? "" : String(r[i]).trim();
    obj[key] = (key === "source_url" && value === "") ? "not found" : value;
  });
  return obj;
}

function appendLead_(data) {
  const sh = getSheet_();
  const row = FIELD_ORDER.map(function (key) {
    const value = data[key] == null ? "" : String(data[key]);
    if (key === "source_url") {
      return value.trim() || "not found";
    }
    return value;
  });
  sh.appendRow(row);
  return { ok: true, action: "append", row: sh.getLastRow(), company_name: row[0] };
}

/**
 * Update an existing lead IN PLACE by exact company name (column A).
 * Never appends a duplicate row and never moves or deletes columns.
 * Only known FIELD_ORDER keys supplied in `updates` are written.
 */
function findLeadRow_(companyName) {
  const sh = getSheet_();
  const last = sh.getLastRow();
  if (last < 2) return -1;
  const target = String(companyName == null ? "" : companyName).trim().toLowerCase();
  if (!target) return -1;
  const values = sh.getRange(2, 1, last - 1, 1).getValues();
  for (let i = 0; i < values.length; i++) {
    const cell = values[i][0] == null ? "" : String(values[i][0]).trim().toLowerCase();
    if (cell === target) return i + 2;
  }
  return -1;
}

function updateLead_(companyName, updates) {
  const sh = getSheet_();
  const rowNum = findLeadRow_(companyName);
  const name = String(companyName == null ? "" : companyName).trim();
  if (rowNum === -1) {
    return { ok: false, action: "update_lead", row: 0, company_name: name, error: "Company not found; no row added" };
  }
  const updatedFields = [];
  Object.keys(updates || {}).forEach(function (key) {
    const col = FIELD_ORDER.indexOf(key);
    if (col === -1) return;
    let value = updates[key] == null ? "" : String(updates[key]);
    if (key === "source_url") value = value.trim() || "not found";
    sh.getRange(rowNum, col + 1).setValue(value);
    updatedFields.push(key);
  });
  return { ok: true, action: "update_lead", row: rowNum, company_name: name, updated_fields: updatedFields };
}

/** Read-only: most recent leads of ANY status, newest first (append order). */
function listLeads_(limit) {
  const sh = getSheet_();
  const last = sh.getLastRow();
  if (last < 2) {
    return [];
  }
  const capped = Math.min(Math.max(Number(limit) || 20, 1), 50);
  const count = Math.min(capped, last - 1);
  const startRow = last - count + 1;
  const values = sh.getRange(startRow, 1, count, HEADERS.length).getValues();
  const out = [];
  for (let i = values.length - 1; i >= 0; i--) {
    out.push(rowToObj_(values[i]));
  }
  return out;
}

/** Backward-compatible read-only action: APPROVED rows only. */
function getApproved_() {
  const sh = getSheet_();
  const last = sh.getLastRow();
  if (last < 2) {
    return [];
  }
  const values = sh.getRange(2, 1, last - 1, HEADERS.length).getValues();
  const out = [];
  values.forEach(function (r) {
    if (String(r[12] == null ? "" : r[12]).trim().toUpperCase() === "APPROVED") {
      out.push(rowToObj_(r));
    }
  });
  return out;
}

function markSent_(email) {
  const sh = getSheet_();
  const last = sh.getLastRow();
  if (last < 2 || !email) {
    return { ok: true, action: "mark_sent", marked: 0 };
  }
  const values = sh.getRange(2, 1, last - 1, HEADERS.length).getValues();
  const target = String(email).trim().toLowerCase();
  let marked = 0;
  values.forEach(function (r, idx) {
    if (String(r[6] == null ? "" : r[6]).trim().toLowerCase() === target) {
      sh.getRange(idx + 2, 13).setValue("SENT");
      marked++;
    }
  });
  return { ok: true, action: "mark_sent", marked: marked };
}

function doPost(e) {
  try {
    const params = JSON.parse(e.postData.contents);
    if (!isAuthorized_(params.secret)) {
      return jsonOutput_({ ok: false, error: "Unauthorized" });
    }
    const action = params.action || "append";
    if (action === "append") {
      return jsonOutput_(appendLead_(params.data || {}));
    }
    if (action === "update_lead") {
      const data = params.data || {};
      return jsonOutput_(updateLead_(data.company_name || params.company_name, data.updates || data));
    }
    if (action === "list_leads") {
      return jsonOutput_(listLeads_(params.limit));
    }
    if (action === "get_approved") {
      return jsonOutput_(getApproved_());
    }
    if (action === "mark_sent") {
      return jsonOutput_(markSent_(params.email));
    }
    return jsonOutput_({ ok: false, error: "Unknown action" });
  } catch (err) {
    return jsonOutput_({ ok: false, error: String(err) });
  }
}

function doGet(e) {
  try {
    const p = e.parameter || {};
    if (!isAuthorized_(p.secret)) {
      return jsonOutput_({ ok: false, error: "Unauthorized" });
    }
    const action = p.action || "list_leads";
    if (action === "list_leads") {
      return jsonOutput_(listLeads_(p.limit));
    }
    if (action === "get_approved") {
      return jsonOutput_(getApproved_());
    }
    return jsonOutput_({ ok: false, error: "Unknown action" });
  } catch (err) {
    return jsonOutput_({ ok: false, error: String(err) });
  }
}
