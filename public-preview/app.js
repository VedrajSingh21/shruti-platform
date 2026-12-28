"use strict";
const views = Object.freeze({
  newsroom: ["Stored fictional source correction","150 → 175 books","An editor changed the source quantity. Shruti invalidated the old edition; real Hindi narration and contextual transcription screening were recorded for the corrected version. This is a source revision, not a discovered TTS error.","newsroom-fictional-correction.png","Actual newsroom correction desk screenshot"],
  anatomy: ["Actual DSP","Measure the recording","Waveform, pitch, loudness and experimental pause and breath candidates are computed from the selected audio samples. This capture shows the fictional generated recording.","anatomy-generated-fictional.png","Actual measured Voice Anatomy screenshot"],
  comparison: ["Actual computed comparison","Compare two recordings","Real measured differences from the two fictional source revisions. These clips have different wording; acoustic differences alone are not a listening preference.","comparison-generated-fictional.png","Actual generated speech comparison screenshot"],
  studio: ["Empty workspace capture","Generate narration","The complete local Studio supports persistent scripts and real Sarvam generation with authorized credentials. This screenshot is the empty editor, not a completed generation.","studio.png","Actual empty Voice Studio screenshot"],
  beta: ["Empty, live-disabled workspace capture","Controlled experiments","The Beta Lab prepares exact request plans and separates screening from independent listening. Restricted beta validation is pending; this screenshot does not demonstrate a live result.","beta-lab.png","Actual live-disabled Beta Lab screenshot"]
});
const buttons = [...document.querySelectorAll("[data-view]")];
for (const button of buttons) {
  button.addEventListener("click", () => {
    const view = views[button.dataset.view];
    if (!view) return;
    for (const candidate of buttons) candidate.setAttribute("aria-pressed", String(candidate === button));
    document.getElementById("view-tag").textContent = view[0];
    document.getElementById("view-title").textContent = view[1];
    document.getElementById("view-description").textContent = view[2];
    const image = document.getElementById("view-image");
    image.src = "assets/" + view[3]; image.alt = view[4];
    document.getElementById("view-link").href = image.src;
  });
}
