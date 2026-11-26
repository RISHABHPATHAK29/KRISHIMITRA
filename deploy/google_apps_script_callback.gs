/**
 * KrishiMitra — Google Apps Script Callback Email Relay
 * ----------------------------------------------------
 * Setup (takes ~60 seconds, zero Gmail passwords needed):
 *   1. Open https://script.google.com while signed in to the intended account.
 *   2. Click "New project" and paste this entire script.
 *   3. Click "Deploy" -> "New deployment" -> Type: "Web app"
 *      - Execute as: "Me"
 *      - Who has access: "Anyone"
 *   4. Click "Deploy", authorize Gmail permission once, and copy the Web App URL.
 *   5. In Project Settings > Script properties, set TARGET_EMAIL to the callback recipient.
 *   6. Paste into your .env file:
 *        GOOGLE_SCRIPT_WEBHOOK_URL=https://script.google.com/macros/s/.../exec
 */

const OPTIONAL_SECRET = ""; // Optional: match GOOGLE_SCRIPT_SECRET in .env

function doPost(e) {
  try {
    const data = JSON.parse((e && e.postData && e.postData.contents) || "{}");

    if (OPTIONAL_SECRET && data.secret !== OPTIONAL_SECRET) {
      return ContentService.createTextOutput(
        JSON.stringify({ status: "error", message: "Unauthorized" })
      ).setMimeType(ContentService.MimeType.JSON);
    }

    const to =
      data.to || PropertiesService.getScriptProperties().getProperty("TARGET_EMAIL");
    if (!to) {
      throw new Error("Set TARGET_EMAIL in the Apps Script project properties.");
    }
    const subject = data.subject || ("[KrishiMitra] Callback Request — " + (data.name || "Farmer"));
    const body = data.body || (
      "Reference: " + (data.reference_id || "-") + "\n" +
      "Time (IST): " + (data.created_at_ist || "-") + "\n" +
      "Name: " + (data.name || "-") + "\n" +
      "Phone: " + (data.phone || "-") + "\n" +
      "Page: " + (data.page || "-") + "\n\n" +
      "Message:\n" + (data.message || "")
    );

    MailApp.sendEmail({
      to: to,
      subject: subject,
      body: body,
    });

    return ContentService.createTextOutput(
      JSON.stringify({ status: "ok", reference_id: data.reference_id || "" })
    ).setMimeType(ContentService.MimeType.JSON);
  } catch (err) {
    return ContentService.createTextOutput(
      JSON.stringify({ status: "error", message: String(err) })
    ).setMimeType(ContentService.MimeType.JSON);
  }
}
