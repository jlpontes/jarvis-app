import type { Turn, Working } from '@/api/client'

/** Uma pergunta ainda sem resposta. `working` chega assim que o Jarvis começa a tratar dela. */
export type OpenQuestion = { key: string; text: string; working?: Working }

/**
 * Junta o que esta tela perguntou com o que o Jarvis diz estar respondendo. Assim a pergunta feita
 * em outro aparelho, ou antes de recarregar a página, também aparece. As dos outros vêm primeiro.
 */
export function openQuestions(asked: string[], working: Working[], answered: number[]): OpenQuestion[] {
  const left = working.filter((w) => !answered.includes(w.turn_id)) // a resposta já está na conversa
  const mine = asked.map((text, i): OpenQuestion => {
    const at = left.findIndex((w) => w.text === text)
    return { key: `minha-${i}`, text, working: at < 0 ? undefined : left.splice(at, 1)[0] }
  })
  return [...left.map((w) => ({ key: `outra-${w.turn_id}`, text: w.text, working: w })), ...mine]
}

type Sources = { working: () => Promise<Working[]>; turns: () => Promise<Turn[]>; wait: () => Promise<unknown> }
const TRIES = 3

/**
 * A ligação caiu no meio (o celular bloqueou a tela), mas o Jarvis segue respondendo: espera por
 * ele em vez de devolver o texto, que mandado de novo anotaria tudo em dobro.
 * `null` = a pergunta não chegou.
 */
export async function recoverAnswer(text: string, after: number, { working, turns, wait }: Sources): Promise<Turn | null> {
  for (let failures = 0; failures < TRIES; ) {
    try {
      if (!(await working()).some((w) => w.text === text)) {
        return (await turns()).find((turn) => turn.id > after && turn.user_text === text) ?? null
      }
      failures = 0
    } catch {
      failures += 1
      if (failures === TRIES) break
    }
    await wait()
  }
  return null
}
