"""A microphone button that stops by itself after a pause (voice intake design).

Streamlit's own recorder needs a tap to stop. This one listens in the browser, stops after
2.5 seconds of quiet (or 30 seconds, or 8 seconds with no speech), and hands over a 16 kHz
mono WAV. Nothing is saved. The markup and script are fixed text: never put data in them.
"""

import base64
import binascii

import streamlit as st

# "threshold" and "cap" are loudness (root mean square): speech must stand above the room's
# noise, between those two.
SETTINGS = {"pause": 2.5, "max": 30, "wait": 8, "threshold": 0.012, "cap": 0.04}

_HTML = """
<button type="button" aria-pressed="false">Tap to speak</button>
<div class="meter" aria-hidden="true"><span></span></div>
<p class="status" aria-live="polite"></p>
"""

_CSS = """
:host { display: block; }
button { font: inherit; font-weight: 700; min-height: 48px; padding: 0 24px; cursor: pointer;
  color: #FFFFFF; background: #111111; border: 2px solid #111111; border-radius: 10px;
  touch-action: manipulation; user-select: none; }
button[aria-pressed="true"] { color: #111111; background: #FFFFFF; }
button:focus-visible { outline: 3px solid rgba(17, 17, 17, 0.5); outline-offset: 2px; }
.meter { height: 6px; margin-top: 12px; border-radius: 999px; background: #EFEFEF;
  overflow: hidden; }
.meter span { display: block; height: 100%; width: 0; background: #111111; }
.status { margin: 8px 0 0; font-size: 14px; color: #55585C; }
"""

_JS = r"""
const sessions = new WeakMap()

// Down to 16 kHz through a low-pass filter (a windowed sinc), so that higher sounds are
// removed instead of folding down into the speech.
function resample(sound, from, to) {
  const ratio = from / to
  const cut = 0.45 / Math.max(1, ratio) // cycles a sample, just under what `to` can hold
  const half = Math.ceil(16 * Math.max(1, ratio))
  // The filter for each of 256 places between two samples, worked out once.
  const steps = 256
  const filters = Array.from({ length: steps + 1 }, (_, step) => {
    const weights = new Float32Array(2 * half + 1)
    let total = 0
    for (let j = 0; j <= 2 * half; j++) {
      const x = j - half - step / steps
      const sinc = x === 0 ? 2 * cut : Math.sin(2 * Math.PI * cut * x) / (Math.PI * x)
      weights[j] = sinc * (0.54 + 0.46 * Math.cos(Math.PI * x / half))
      total += weights[j]
    }
    return weights.map((weight) => weight / total)
  })
  const out = new Float32Array(Math.floor(sound.length / ratio))
  for (let i = 0; i < out.length; i++) {
    const at = i * ratio
    const whole = Math.floor(at)
    const weights = filters[Math.round((at - whole) * steps)]
    const start = whole - half
    const end = Math.min(2 * half, sound.length - 1 - start)
    let sum = 0
    for (let j = Math.max(0, -start); j <= end; j++) sum += sound[start + j] * weights[j]
    out[i] = sum
  }
  return out
}

function wavBase64(chunks, rate) {
  const length = chunks.reduce((sum, chunk) => sum + chunk.length, 0)
  const all = new Float32Array(length)
  let offset = 0
  for (const chunk of chunks) { all.set(chunk, offset); offset += chunk.length }
  const samples = Int16Array.from(resample(all, rate, 16000),
    (v) => Math.max(-1, Math.min(1, v)) * 32767)
  const bytes = new Uint8Array(44 + samples.length * 2)
  const view = new DataView(bytes.buffer)
  const text = (at, words) => [...words].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)))
  text(0, 'RIFF'); view.setUint32(4, 36 + samples.length * 2, true); text(8, 'WAVE')
  text(12, 'fmt '); view.setUint32(16, 16, true); view.setUint16(20, 1, true)
  view.setUint16(22, 1, true); view.setUint32(24, 16000, true)
  view.setUint32(28, 32000, true); view.setUint16(32, 2, true); view.setUint16(34, 16, true)
  text(36, 'data'); view.setUint32(40, samples.length * 2, true)
  samples.forEach((sample, i) => view.setInt16(44 + i * 2, sample, true))
  let binary = ''
  for (let i = 0; i < bytes.length; i += 0x8000) {
    binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000))
  }
  return btoa(binary)
}

export default function recorder(component) {
  const { data, parentElement, setTriggerValue } = component
  const button = parentElement.querySelector('button')
  const meter = parentElement.querySelector('.meter span')
  const status = parentElement.querySelector('.status')
  const show = (label, words, pressed) => {
    button.textContent = label
    button.setAttribute('aria-pressed', String(pressed))
    status.textContent = words
    if (!pressed) meter.style.width = '0%'
  }

  function finish(send) {
    const session = sessions.get(button)
    if (!session) return
    sessions.delete(button)
    session.processor.onaudioprocess = null
    session.source.disconnect()
    session.processor.disconnect()
    session.stream.getTracks().forEach((track) => track.stop())
    const rate = session.audio.sampleRate
    session.audio.close()
    if (!send) {
      show('Tap to speak', "I didn't hear anything. Tap and speak again.", false)
      return
    }
    show('Tap to speak', 'Got it. Reading what you said…', false)
    setTriggerValue('clip', wavBase64(session.chunks, rate))
  }

  async function start() {
    let stream
    try {
      // The filters made for calls blur words for the speech model, so they are off. The
      // level control stays, so a quiet voice still carries.
      stream = await navigator.mediaDevices.getUserMedia({
        audio: { channelCount: 1, echoCancellation: false, noiseSuppression: false, autoGainControl: true },
      })
    } catch (error) {
      show('Tap to speak', 'The microphone is blocked. Allow it in the browser, then tap again.', false)
      return
    }
    const audio = new AudioContext()
    await audio.resume()
    const source = audio.createMediaStreamSource(stream)
    const processor = audio.createScriptProcessor(2048, 1, 1)
    const session = { stream, audio, source, processor, chunks: [], total: 0, quiet: 0, noise: data.cap, spoken: false }
    sessions.set(button, session)
    processor.onaudioprocess = (event) => {
      const input = event.inputBuffer.getChannelData(0)
      session.chunks.push(new Float32Array(input))
      const level = Math.sqrt(input.reduce((sum, v) => sum + v * v, 0) / input.length)
      const seconds = input.length / audio.sampleRate
      session.total += seconds
      session.noise = Math.min(session.noise, level)
      const limit = Math.min(data.cap, Math.max(data.threshold, session.noise * 3))
      if (level > limit) { session.spoken = true; session.quiet = 0 } else session.quiet += seconds
      meter.style.width = Math.min(100, level * 500) + '%'
      status.textContent = session.spoken ? 'Listening… it stops when you pause.' : 'Listening… speak now.'
      if (session.total >= data.max || (session.spoken && session.quiet >= data.pause) ||
          (!session.spoken && session.total >= data.wait)) {
        finish(session.spoken)
      }
    }
    source.connect(processor)
    processor.connect(audio.destination)
    show('Stop', 'Listening… speak now.', true)
  }

  button.onclick = () => {
    const session = sessions.get(button)
    if (session) finish(session.spoken)
    else start()
  }
  if (!sessions.get(button)) {
    show('Tap to speak', 'It stops by itself when you pause.', false)
  }
  return () => setTimeout(() => { if (!button.isConnected) finish(false) }, 0)
}
"""

_component = st.components.v2.component("sur_voice_recorder", html=_HTML, css=_CSS, js=_JS)


def decode(clip) -> bytes | None:
    """The recording the browser sent, or None when there is none or it is not readable."""
    if not isinstance(clip, str) or not clip:
        return None
    try:
        return base64.b64decode(clip, validate=True)
    except binascii.Error:
        return None


def record(key: str) -> bytes | None:
    """Draw the microphone. Returns a recording once, on the run when it stopped."""
    result = _component(key=key, data=SETTINGS, on_clip_change=lambda: None)
    return decode(result.clip)
