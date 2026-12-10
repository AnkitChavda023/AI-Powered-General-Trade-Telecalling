interface SpeechAlt {
  transcript: string
  confidence: number
}
interface SpeechResultLike {
  isFinal: boolean
  0: SpeechAlt
}
interface SpeechEventLike {
  resultIndex: number
  results: ArrayLike<SpeechResultLike>
}
interface Recognizer {
  lang: string
  continuous: boolean
  interimResults: boolean
  maxAlternatives: number
  start(): void
  stop(): void
  abort(): void
  onresult: ((e: SpeechEventLike) => void) | null
  onerror: ((e: { error: string }) => void) | null
  onend: (() => void) | null
  onspeechstart: (() => void) | null
}

type RecognizerCtor = new () => Recognizer

function recognizerCtor(): RecognizerCtor | null {
  const w = window as unknown as { SpeechRecognition?: RecognizerCtor; webkitSpeechRecognition?: RecognizerCtor }
  return w.SpeechRecognition ?? w.webkitSpeechRecognition ?? null
}

export const sttSupported = () => recognizerCtor() !== null
export const ttsSupported = () => 'speechSynthesis' in window

export interface ListenHandlers {
  onInterim: (text: string) => void
  onFinal: (text: string, confidence: number | null) => void
  onSpeechStart?: () => void
  onEnd: () => void
  onError: (err: string) => void
}

export class Listener {
  private rec: Recognizer | null = null
  private finalSent = false

  start(locale: string, h: ListenHandlers): boolean {
    const Ctor = recognizerCtor()
    if (!Ctor) return false
    this.stop()
    const rec = new Ctor()
    rec.lang = locale
    rec.continuous = false
    rec.interimResults = true
    rec.maxAlternatives = 1
    this.finalSent = false
    rec.onspeechstart = () => h.onSpeechStart?.()
    rec.onresult = (e) => {
      let interim = ''
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const r = e.results[i]
        if (r.isFinal) {
          if (!this.finalSent) {
            this.finalSent = true
            const c = r[0].confidence
            h.onFinal(r[0].transcript.trim(), c > 0 ? c : null)
          }
        } else {
          interim += r[0].transcript
        }
      }
      if (interim) h.onInterim(interim)
    }
    rec.onerror = (e) => {
      if (e.error !== 'no-speech' && e.error !== 'aborted') h.onError(e.error)
    }
    rec.onend = () => {
      this.rec = null
      h.onEnd()
    }
    this.rec = rec
    try {
      rec.start()
    } catch {
      this.rec = null
      return false
    }
    return true
  }

  stop() {
    if (this.rec) {
      this.rec.onend = null
      this.rec.abort()
      this.rec = null
    }
  }

  get active() {
    return this.rec !== null
  }
}

function pickVoice(locale: string): SpeechSynthesisVoice | null {
  const voices = window.speechSynthesis.getVoices()
  const lang = locale.split('-')[0]
  const exact = voices.filter((v) => v.lang.replace('_', '-').toLowerCase() === locale.toLowerCase())
  const sameLang = voices.filter((v) => v.lang.toLowerCase().startsWith(lang))
  const pool = exact.length ? exact : sameLang
  if (!pool.length) return null
  const score = (v: SpeechSynthesisVoice) =>
    (/natural|online|neural/i.test(v.name) ? 4 : 0) +
    (/swara|pallavi|shruti|gagan|sapna|aarohi|dhwani|sobhana|tanishaa|neerja|kalpana|heera|google/i.test(v.name) ? 2 : 0) +
    (/female|swara|pallavi|shruti|sapna|aarohi|dhwani|sobhana|tanishaa|neerja|kalpana|heera/i.test(v.name) ? 1 : 0)
  return [...pool].sort((a, b) => score(b) - score(a))[0]
}

export function voiceAvailable(locale: string): boolean {
  return ttsSupported() && pickVoice(locale) !== null
}

function splitSentences(text: string): string[] {
  const parts = text.match(/[^.?!।]+[.?!।]*/g) ?? [text]
  const sentences: string[] = []
  for (const part of parts) {
    const piece = part.trim()
    if (!piece) continue
    const last = sentences.length - 1
    if (last >= 0 && sentences[last].length < 14) sentences[last] = `${sentences[last]} ${piece}`
    else sentences.push(piece)
  }
  return sentences
}

interface SpeechItem {
  text: string
  locale: string
  language: string
  clips: Promise<string | null>[]
}

const BROWSER_RATE: Record<string, number> = { calm: 1.0, natural: 1.1, brisk: 1.25, fast: 1.4 }

export class Speaker {
  private queue: SpeechItem[] = []
  private speaking = false
  private audio: HTMLAudioElement | null = null
  private generation = 0
  private abort = new AbortController()
  onIdle: (() => void) | null = null
  onStart: (() => void) | null = null
  enabled = true
  neural = true
  pace = 'natural'
  onSource: ((source: 'natural' | 'browser') => void) | null = null

  speak(text: string, locale: string, language: string) {
    if (!this.enabled || !text.trim()) {
      if (!this.speaking && this.queue.length === 0) this.onIdle?.()
      return
    }
    const clips = this.neural ? splitSentences(text).map((s) => this.fetchClip(s, language)) : []
    this.queue.push({ text, locale, language, clips })
    if (!this.speaking) void this.next()
  }

  private async fetchClip(sentence: string, language: string): Promise<string | null> {
    try {
      const url = `/api/tts?language=${encodeURIComponent(language)}&pace=${this.pace}&text=${encodeURIComponent(sentence)}`
      const res = await fetch(url, { signal: this.abort.signal })
      if (!res.ok) return null
      return URL.createObjectURL(await res.blob())
    } catch {
      return null
    }
  }

  private async next() {
    const item = this.queue.shift()
    if (!item) {
      this.speaking = false
      this.onIdle?.()
      return
    }
    const generation = this.generation
    this.speaking = true
    this.onStart?.()
    if (item.clips.length === 0) {
      await this.browserSpeak(item.text, item.locale, generation)
    } else {
      const sentences = splitSentences(item.text)
      for (let i = 0; i < item.clips.length; i++) {
        const url = await item.clips[i]
        if (generation !== this.generation) return
        if (url) await this.playClip(url, generation)
        else await this.browserSpeak(sentences[i] ?? item.text, item.locale, generation)
        if (generation !== this.generation) return
      }
    }
    if (generation === this.generation) void this.next()
  }

  private playClip(url: string, generation: number): Promise<void> {
    return new Promise((resolve) => {
      const audio = new Audio(url)
      this.onSource?.('natural')
      this.audio = audio
      const done = () => {
        URL.revokeObjectURL(url)
        if (this.audio === audio) this.audio = null
        resolve()
      }
      audio.onended = done
      audio.onerror = done
      audio.play().catch(done)
      if (generation !== this.generation) done()
    })
  }

  private browserSpeak(text: string, locale: string, generation: number): Promise<void> {
    return new Promise((resolve) => {
      if (!ttsSupported() || generation !== this.generation) return resolve()
      this.onSource?.('browser')
      const u = new SpeechSynthesisUtterance(text.replace(/[*_#]/g, ''))
      const voice = pickVoice(locale) ?? pickVoice('en-IN')
      if (voice) u.voice = voice
      u.lang = voice?.lang ?? locale
      u.rate = BROWSER_RATE[this.pace] ?? 1.1
      u.onend = () => resolve()
      u.onerror = () => resolve()
      window.speechSynthesis.speak(u)
    })
  }

  cancel() {
    this.generation++
    this.queue = []
    this.speaking = false
    this.abort.abort()
    this.abort = new AbortController()
    if (this.audio) {
      this.audio.pause()
      this.audio = null
    }
    if (ttsSupported()) window.speechSynthesis.cancel()
  }

  get busy() {
    return this.speaking
  }
}

if (ttsSupported()) {
  window.speechSynthesis.getVoices()
  window.speechSynthesis.onvoiceschanged = () => window.speechSynthesis.getVoices()
}
