import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

function makeEnv(rows) {
  const grid = rows.map((r) => r.slice());
  const sheet = {
    getLastRow: () => grid.length,
    getLastColumn: () => Math.max(0, ...grid.map((r) => r.length)),
    appendRow: (row) => grid.push(row.slice()),
    setFrozenRows: () => {},
    getRange: (row, col, numRows = 1, numCols = 1) => ({
      getValues: () => {
        const out = [];
        for (let i = 0; i < numRows; i++) {
          const r = grid[row - 1 + i] || [];
          const line = [];
          for (let j = 0; j < numCols; j++) {
            line.push(r[col - 1 + j] === undefined ? "" : r[col - 1 + j]);
          }
          out.push(line);
        }
        return out;
      },
      setValue: (v) => {
        if (!grid[row - 1]) grid[row - 1] = [];
        grid[row - 1][col - 1] = v;
      },
    }),
  };
  const sandbox = {
    SpreadsheetApp: { getActiveSpreadsheet: () => ({ getSheetByName: () => sheet }) },
    PropertiesService: { getScriptProperties: () => ({ getProperty: () => "test-sheet-secret" }) },
    ContentService: {
      createTextOutput: (text) => ({ text, setMimeType: () => ({ text, json: () => JSON.parse(text) }) }),
      MimeType: { JSON: "json" },
    },
  };
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync("boss/apps_script.gs", "utf8"), sandbox);
  return { sandbox, grid };
}

const OLD_HEADERS = [
  "Company Name", "Trigger Summary", "Package", "Contact Name", "LinkedIn URL",
  "Website", "Email", "Phone", "WA Link", "Subject", "Body", "DM Copy", "Status",
];
const OLD_ROW_1 = ["Old Co 1", "Trigger 1", "Pilot", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "S", "B", "D", "PENDING"];
const OLD_ROW_2 = ["Old Co 2", "Trigger 2", "Team", "N/A", "N/A", "N/A", "N/A", "N/A", "N/A", "S", "B", "D", "SENT"];

test("adds Source URL at column 14 without shifting or deleting existing 13 columns", () => {
  const { sandbox, grid } = makeEnv([OLD_HEADERS, OLD_ROW_1, OLD_ROW_2]);
  const res = sandbox.doPost({
    postData: {
      contents: JSON.stringify({
        secret: "test-sheet-secret",
        action: "append",
        data: { company_name: "Taj Hotel Lucknow", status: "PENDING", source_url: "https://example.com/taj" },
      }),
    },
  });
  assert.equal(res.json().ok, true);
  assert.deepEqual(grid[0].slice(0, 13), OLD_HEADERS);
  assert.equal(grid[0][13], "Source URL");
  assert.deepEqual(grid[1].slice(0, 13), OLD_ROW_1);
  assert.deepEqual(grid[2].slice(0, 13), OLD_ROW_2);
  assert.equal(grid[3][0], "Taj Hotel Lucknow");
  assert.equal(grid[3][13], "https://example.com/taj");
});

test("list_leads returns most recent leads of ANY status, newest first, with 'not found' on old rows", () => {
  const { sandbox } = makeEnv([OLD_HEADERS, OLD_ROW_1, OLD_ROW_2]);
  const res = sandbox.doGet({ parameter: { secret: "test-sheet-secret", action: "list_leads", limit: "10" } });
  const leads = res.json();
  assert.equal(leads.length, 2);
  assert.equal(leads[0].company_name, "Old Co 2"); // newest row first
  assert.equal(leads[0].status, "SENT");
  assert.equal(leads[0].source_url, "not found");
  assert.equal(leads[1].status, "PENDING");
  assert.equal(leads[1].source_url, "not found");
});

test("append defaults missing source_url to 'not found'", () => {
  const { sandbox, grid } = makeEnv([OLD_HEADERS, OLD_ROW_1]);
  sandbox.doPost({
    postData: { contents: JSON.stringify({ secret: "test-sheet-secret", action: "append", data: { company_name: "No URL Co", status: "PENDING" } }) },
  });
  const res = sandbox.doGet({ parameter: { secret: "test-sheet-secret", action: "list_leads" } });
  assert.equal(res.json()[0].company_name, "No URL Co");
  assert.equal(res.json()[0].source_url, "not found");
  assert.equal(grid[0][13], "Source URL");
});

test("list_leads with wrong secret is unauthorized", () => {
  const { sandbox } = makeEnv([OLD_HEADERS, OLD_ROW_1]);
  const res = sandbox.doGet({ parameter: { secret: "wrong", action: "list_leads" } });
  assert.equal(res.json().ok, false);
  assert.equal(res.json().error, "Unauthorized");
});

test("update_lead edits the matching row in place without adding duplicates", () => {
  const { sandbox, grid } = makeEnv([OLD_HEADERS, OLD_ROW_1, OLD_ROW_2]);
  const res = sandbox.doPost({
    postData: {
      contents: JSON.stringify({
        secret: "test-sheet-secret",
        action: "update_lead",
        data: {
          company_name: "Old Co 1",
          updates: {
            email: "info@oldco1.in",
            phone: "+91 522 671 1000",
            source_url: "https://oldco1.in/contact-us",
          },
        },
      }),
    },
  });
  const body = res.json();
  assert.equal(body.ok, true);
  assert.equal(body.row, 2);
  assert.equal(grid.length, 3); // no appended row
  assert.equal(grid[1][6], "info@oldco1.in");
  assert.equal(grid[1][7], "+91 522 671 1000");
  assert.equal(grid[1][13], "https://oldco1.in/contact-us");
  assert.deepEqual(grid[1].slice(0, 6), OLD_ROW_1.slice(0, 6)); // other columns untouched
  assert.deepEqual(grid[2], OLD_ROW_2); // other row untouched
});

test("update_lead refuses unknown company and does not append", () => {
  const { sandbox, grid } = makeEnv([OLD_HEADERS, OLD_ROW_1]);
  const res = sandbox.doPost({
    postData: {
      contents: JSON.stringify({
        secret: "test-sheet-secret",
        action: "update_lead",
        data: { company_name: "Unknown Co", updates: { email: "x@y.in" } },
      }),
    },
  });
  assert.equal(res.json().ok, false);
  assert.equal(grid.length, 2);
});
