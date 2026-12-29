// Paste into the toy inventory sheet (Extensions > Apps Script), then Deploy > New deployment > Web app,
// "Execute as: Me", "Who has access: Anyone". KEY must equal SHEET_WEBHOOK_KEY in .env.
// Orders go to a separate private spreadsheet, because the inventory sheet is readable by anyone with its link.
const KEY = 'PASTE_SHEET_WEBHOOK_KEY';

function doPost(e) {
  const d = JSON.parse(e.postData.contents);
  if (d.key !== KEY) return reply(false);
  const lock = LockService.getScriptLock();
  lock.waitLock(20000);
  try {
    const log = ordersSheet();
    const ids = log.getRange(1, 1, log.getLastRow(), 1).getValues().map(r => r[0]);
    const row = ids.indexOf(d.id) + 1;
    if (d.event === 'paid') {
      if (row) log.getRange(row, 8).setValue('PAID (sandbox)');
    } else if (!row) { // a repeated call must not take stock twice
      takeStock(d.item, Number(d.qty));
      log.appendRow([d.id, new Date(), d.item, d.qty, d.total, safe(d.customer), safe(d.address), 'not paid']);
    }
    return reply(true);
  } finally {
    lock.releaseLock();
  }
}

function takeStock(name, qty) {
  const book = SpreadsheetApp.getActiveSpreadsheet();
  const sheet = book.getSheetByName('Inventory') || book.getSheets()[0];
  const rows = sheet.getDataRange().getValues();
  const head = rows[0].map(h => String(h).trim().toLowerCase());
  const col = names => head.findIndex(h => names.indexOf(h) >= 0);
  const n = col(['name', 'product', 'item', 'title']);
  const s = col(['stock', 'qty', 'quantity']);
  for (let i = 1; i < rows.length; i++) {
    if (String(rows[i][n]).trim() === name && rows[i][s] !== '') {
      sheet.getRange(i + 1, s + 1).setValue(Math.max(0, Number(rows[i][s]) - qty));
      return;
    }
  }
}

function ordersSheet() {
  const props = PropertiesService.getScriptProperties();
  let id = props.getProperty('ORDERS_ID');
  if (!id) {
    const book = SpreadsheetApp.create('Toy shop orders');
    book.getSheets()[0].appendRow(['Order', 'Date', 'Item', 'Qty', 'Total Rs.', 'Customer', 'Address', 'Payment']);
    id = book.getId();
    props.setProperty('ORDERS_ID', id);
  }
  return SpreadsheetApp.openById(id).getSheets()[0];
}

// Customer text must never be read as a formula.
const safe = v => /^[=+\-@]/.test(String(v)) ? "'" + v : String(v);
const reply = ok => ContentService.createTextOutput(JSON.stringify({ ok })).setMimeType(ContentService.MimeType.JSON);
