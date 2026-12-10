const MIC_RATE = 16000
const VOICE_RATE = 24000
const MIN_VOICE_LEVEL = 0.03
const VOICE_OVER_NOISE = 3
const VOICE_CHUNKS = 2

function loudness(pcm: ArrayBuffer) {
  const samples = new Int16Array(pcm)
  const energy = samples.reduce((sum, s) => sum + (s / 32768) ** 2, 0)
  return Math.sqrt(energy / samples.length)
}

const CAPTURE_WORKLET = `
class Capture extends AudioWorkletProcessor {
  constructor() {
    super()
    this.buffer = new Int16Array(1600)
    this.length = 0
  }
  process(inputs) {
    const channel = inputs[0][0]
    if (!channel) return true
    for (let i = 0; i < channel.length; i++) {
      this.buffer[this.length++] = Math.max(-1, Math.min(1, channel[i])) * 32767
      if (this.length === this.buffer.length) {
        this.port.postMessage(this.buffer.slice().buffer)
        this.length = 0
      }
    }
    return true
  }
}
registerProcessor('capture', Capture)
`

export class LiveAudio {
  private micContext: AudioContext | null = null
  private stream: MediaStream | null = null
  private output = new AudioContext({ sampleRate: VOICE_RATE })
  private sources = new Set<AudioBufferSourceNode>()
  private nextStart = 0
  private noise = 0.01
  private loudChunks = 0
  private generating = false
  private dropping = false
  muted = false
  onVoice: (() => void) | null = null
  onSpeaking: ((speaking: boolean) => void) | null = null

  async startMic(onChunk: (pcm: ArrayBuffer) => void) {
    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
    })
    this.micContext = new AudioContext({ sampleRate: MIC_RATE })
    const url = URL.createObjectURL(new Blob([CAPTURE_WORKLET], { type: 'application/javascript' }))
    await this.micContext.audioWorklet.addModule(url)
    URL.revokeObjectURL(url)
    const node = new AudioWorkletNode(this.micContext, 'capture')
    node.port.onmessage = (e: MessageEvent<ArrayBuffer>) => {
      if (this.muted) return
      this.detectVoice(e.data)
      onChunk(e.data)
    }
    this.micContext.createMediaStreamSource(this.stream).connect(node)
  }

  private detectVoice(pcm: ArrayBuffer) {
    const level = loudness(pcm)
    if (level > Math.max(MIN_VOICE_LEVEL, this.noise * VOICE_OVER_NOISE)) {
      this.loudChunks++
      if (this.loudChunks === VOICE_CHUNKS) this.onVoice?.()
      return
    }
    this.loudChunks = 0
    this.noise = this.noise * 0.95 + level * 0.05
  }

  bargeIn() {
    if (this.sources.size === 0) return
    this.dropping = this.generating
    this.interrupt()
  }

  turnDone() {
    this.generating = false
    this.dropping = false
  }

  play(base64: string) {
    this.generating = true
    if (this.dropping || this.output.state === 'closed') return
    const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0))
    const samples = new Int16Array(bytes.buffer, 0, Math.floor(bytes.length / 2))
    const buffer = this.output.createBuffer(1, samples.length, VOICE_RATE)
    buffer.getChannelData(0).set(Array.from(samples, (s) => s / 32768))
    const source = this.output.createBufferSource()
    source.buffer = buffer
    source.connect(this.output.destination)
    this.nextStart = Math.max(this.nextStart, this.output.currentTime + 0.02)
    source.start(this.nextStart)
    this.nextStart += buffer.duration
    this.sources.add(source)
    this.onSpeaking?.(true)
    source.onended = () => {
      this.sources.delete(source)
      if (this.sources.size === 0) this.onSpeaking?.(false)
    }
  }

  interrupt() {
    this.sources.forEach((source) => source.stop())
    this.sources.clear()
    this.nextStart = 0
    this.onSpeaking?.(false)
  }

  stopMic() {
    this.stream?.getTracks().forEach((track) => track.stop())
    this.stream = null
    if (this.micContext && this.micContext.state !== 'closed') void this.micContext.close()
    this.micContext = null
  }

  close() {
    this.stopMic()
    this.interrupt()
    if (this.output.state !== 'closed') void this.output.close()
  }
}
