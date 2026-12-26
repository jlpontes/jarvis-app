/** Lado maior, em pixels: dá para ler um cupom e chega rápido ao servidor. */
const LARGEST = 1600

export type Photo = { blob: Blob; url: string }

export const isPhoto = (file: File) => file.type.startsWith('image/')

/** A imagem que veio num colar (⌘V) ou arrastar, se houver. */
export function photoIn(data: DataTransfer | null): File | null {
  return [...(data?.files ?? [])].find(isPhoto) ?? null
}

/** Reduz e redesenha a foto, girada `turns` vezes 90°. De quebra, isso tira o lugar e a hora que a
 * câmera grava no arquivo. */
export async function shrink(file: File, turns = 0): Promise<Photo> {
  const bitmap = await createImageBitmap(file).catch(() => {
    throw new Error('Não consegui abrir esta imagem. Tente em JPEG ou PNG.')
  })
  const scale = Math.min(1, LARGEST / Math.max(bitmap.width, bitmap.height))
  const canvas = document.createElement('canvas')
  const width = Math.max(1, Math.round(bitmap.width * scale))
  const height = Math.max(1, Math.round(bitmap.height * scale))
  canvas.width = turns % 2 ? height : width
  canvas.height = turns % 2 ? width : height
  const context = canvas.getContext('2d')
  if (!context) throw new Error('Não consegui abrir esta imagem.')
  context.fillStyle = '#fff' // um PNG transparente ficaria preto em JPEG
  context.fillRect(0, 0, canvas.width, canvas.height)
  context.translate(canvas.width / 2, canvas.height / 2)
  context.rotate((turns * Math.PI) / 2)
  context.drawImage(bitmap, -width / 2, -height / 2, width, height)
  bitmap.close()
  const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, 'image/jpeg', 0.85))
  if (!blob) throw new Error('Não consegui abrir esta imagem.')
  return { blob, url: canvas.toDataURL('image/jpeg', 0.85) }
}
