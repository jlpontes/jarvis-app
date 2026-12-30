# Contrato HTTP do Jarvis

Este arquivo é a fonte da verdade da API. O app web só conhece este contrato. Assim, o servidor
em Python pode ser trocado pelo servidor C++ (ou rodar ao lado dele) sem mexer no front.
Depois do M2, qualquer mudança aqui precisa do ok do João.

**Versão:** 0.8.0. A suíte `server/tests/contract/` verifica este contrato por HTTP contra qualquer
servidor: `make contract URL=http://... PASSWORD=... TOKEN=...`.

## Rotas

| Rota | Auth | Estado | Para quê |
|---|---|---|---|
| `GET /api/health` | não | ✅ M0 | `{status, version}` (fora do formato `Response`) |
| `POST /api/login` | não | ✅ M1 | `{password}` → cookie de sessão |
| `POST /api/logout` | não | ✅ M1 | apaga o cookie; desde a 1.0.36, uma cópia dele também deixa de valer |
| `POST /api/logout/all` | sim | ✅ 1.0.36 | encerra a sessão em todos os aparelhos, inclusive neste |
| `GET /api/me` | sim | ✅ M1 | `data: {method: "session" \| "token"}` |
| `GET /api/modules` | sim | ✅ M1 | módulos, ações e o JSON Schema de argumentos e resultado |
| `POST /api/{modulo}/{acao}` | sim | ✅ M1 | corpo = argumentos; resposta = `Response` |
| `POST /api/copy` | sim | ✅ 1.0.33 | `{password}` (12 caracteres ou mais) → o banco inteiro cifrado, em `application/octet-stream`. É a única resposta de sucesso fora do formato `Response`, além de `health` |
| `GET /api/assistant` | sim | ✅ 0.1.0 | `{enabled, voice, turns}`: se a IA e a voz estão ligadas e a conversa recente |
| `POST /api/assistant` | sim | ✅ 0.1.0 | `{text, spoken? = false}` → `Turn` |
| `GET /api/assistant/working` | sim | ✅ 1.0.39 | `Working[]`: as perguntas em andamento, com `steps` (`{text, ok, waiting}`). `turn_id` é o `id` do `Turn` quando ele ficar pronto. A tela lê a cada 0,5 s enquanto houver alguma |
| `POST /api/assistant/stop` | sim | ✅ 1.0.39 | `{turn_id}`: para na hora se a IA está pensando; uma ação já começada termina. A resposta sai pelo `POST /api/assistant` de quem perguntou |
| `POST /api/assistant/decide` | sim | ✅ 0.1.0 | `{proposal_id, approve}` → `Turn` atualizado |
| `POST /api/assistant/decide_all` | sim | ✅ 1.0.40 | `{turn_id, approve}` → `Turn`; responde a todos os cartões abertos daquela resposta, na ordem. Um que falha não impede os outros |
| `POST /api/assistant/undo` | sim | ✅ 1.0.21 | `{turn_id, position}` → `Turn` atualizado; desfaz `actions[position]`, uma vez, até 24 h depois; 400 se aquilo mudou desde então |
| `POST /api/voice/prepare` | sim | ✅ 0.4.0 | o microfone abriu: carrega os modelos em segundo plano |
| `POST /api/assistant/receipt` | sim | ✅ 1.0.9 | corpo com a imagem (JPEG, PNG ou WebP, até 8 MB) → `Receipt`: rascunho de lançamento; nada é gravado. `null` = não deu para ler; `sideways` = a foto está de lado, nada foi aproveitado |
| `POST /api/assistant/payslip` | sim | ✅ 1.0.34 | corpo com o holerite (PDF sem senha ou imagem, até 8 MB) → `Payslip`: rascunho do salário; nada é gravado. `checked` = as linhas somam o líquido; `usual: false` = tem férias, 13º ou bônus; `sideways` como em `receipt` |
| `POST /api/voice/transcribe` | sim | ✅ 0.4.0 | corpo `audio/wav` (mono, 16 bits, 16 kHz, até 60 s) → `{text}` |
| `POST /api/assistant/clear` | sim | ✅ 0.1.0 | apaga a conversa (não mexe em tarefas nem finanças) |

## Formato `Response`

Toda resposta em `/api` (menos `health` e o arquivo de `copy`), de sucesso **ou de erro**:

```json
{ "ok": true, "message": "Tarefa #3 adicionada: Comprar pão", "data": { "id": 3, "...": "..." } }
```

- `message` é para pessoas (em português). `data` é para máquinas; `null` em todo erro.

| Status | Quando | `ok` |
|---|---|---|
| 200 | deu certo | `true` |
| 413 | corpo grande demais: 1 MB, ou 12 MB nas rotas que recebem arquivo | `false` |
| 400 | entrada inválida (JSON, campo faltando, tipo errado) ou erro de regra ("Tarefa #9 não encontrada") | `false` |
| 401 | sem login, cookie inválido ou expirado, token errado, senha errada no login | `false` |
| 404 | módulo, ação ou rota desconhecidos | `false` |
| 429 | login: 5 senhas erradas em 15 min pelo mesmo IP. Cabeçalho `Retry-After` em segundos | `false` |
| 500 | erro inesperado no servidor (detalhes só no log) | `false` |

A API **nunca** responde 422: erros de validação também vêm como 400 + `Response`.

## Autenticação

- **Navegador:** `POST /api/login {"password": "..."}` grava o cookie `jarvis_session`
  (`HttpOnly`, `SameSite=Lax`, `Secure` em produção, `Path=/`). Ele vale 30 dias e é renovado com
  o uso (no máximo uma vez por dia, a resposta traz um `Set-Cookie` novo).
- **Outros clientes:** cabeçalho `Authorization: Bearer <JARVIS_API_TOKEN>`.
- Sem autenticação: `health`, `login`, `logout`. Todo o resto exige login. A checagem de login
  vem antes da validação do corpo: sem login, a resposta é sempre 401.

## Nomes

- Módulos e ações em português, como no C++: `tarefas`, `add`, `listar`, `feito`, `reabrir`,
  `editar`, `remover`.
- Chaves JSON e valores de enum em inglês: `due_date`, `priority: "high"`.
- Datas como `YYYY-MM-DD`; timestamps em UTC, ISO 8601 com `Z` (`2026-11-17T15:00:00Z`).

## Módulo `tarefas`

`Task`:

```json
{
  "id": 3,
  "title": "Comprar pão",
  "due_date": "2026-11-20",
  "due_time": "15:00",
  "priority": "high",
  "done": false,
  "created_at": "2026-11-17T15:00:00Z",
  "done_at": null,
  "repeat": "toda sexta"
}
```

`priority` ∈ `low | medium | high`; `due_date`, `due_time` e `done_at` podem ser `null`. `due_time` é `HH:MM`
no fuso `JARVIS_TZ`, só existe junto de `due_date` e é a hora do aviso.
`repeat` é `null` ou um texto que o servidor lê e escreve igual: `toda segunda e quarta`, `todo dia`,
`todo dia útil`, `todo dia 5`, `a cada 10 dias` (contados da conclusão). Também exige `due_date`.

| Ação | Corpo | `data` |
|---|---|---|
| `add` | `{title, due_date?, due_time?, priority? = "medium", repeat?}` | `Task`; com hora ou repetição e sem dia, o servidor escolhe o primeiro |
| `entender` | `{text}` | `{title, due_date, due_time, repeat}`: o que a frase diz, sem gravar |
| `anotar` | `{text}` | `Task`: entende a frase e grava |
| `listar` | `{filter? = "pending"}`, `filter` ∈ `pending \| all \| today` | `Task[]` |
| `feito` | `{id}` | `Task` (concluída); se ela se repete, a próxima já nasce |
| `reabrir` | `{id}` | `Task` (pendente); a próxima, se ainda aberta, sai |
| `editar` | `{id, title?, due_date?, due_time?, priority?, repeat?}` | `Task` (atualizada) |
| `remover` | `{id}` | `Task` (como estava antes de apagar) |

Regras:

- `id` aceita número (`3`) ou texto (`"3"`, `"#3"`). Qualquer outra coisa (`"abc"`, `"3abc"`,
  `-1`, `0`) é 400.
- `title` não pode ficar vazio (os espaços das pontas são removidos), no máximo 500 caracteres.
- Entrada também aceita apelidos em português: `priority` `baixa | média | alta` e `filter`
  `pendentes | todas | hoje`. A saída é sempre em inglês.
- Campos desconhecidos no corpo são 400.
- `listar`, ordem: pendentes antes de concluídas; atrasadas primeiro; prioridade alta → baixa;
  prazo mais próximo (sem prazo por último); hora (sem hora por último); id. `today` = pendentes com prazo até hoje
  (atrasadas e de hoje). "Hoje" é calculado no fuso `JARVIS_TZ`.
- `editar` muda só os campos enviados. `"due_date": null` apaga o prazo e a hora; corpo só com `id` é 400.
- `due_time` aceita `15:00`, `9:30`, `15h` e `15h30`. Sem `due_date`, vale a próxima vez que o
  relógio marcar essa hora (hoje ou amanhã).
- `feito` numa tarefa concluída e `reabrir` numa pendente são 400.

## Módulo `financas`

`Transaction`: `{id, kind, amount_cents, description, category, date, created_at}`, com `kind` ∈
`expense | income`. **Entrada em reais, saída em centavos:** `amount` aceita `32.5`, `"32,50"` ou
`"R$ 1.250,00"`; `amount_cents` é sempre inteiro e positivo.

| Ação | Corpo | `data` |
|---|---|---|
| `add` | `{description, amount, kind? = "expense", category?, date? = hoje}` | `Transaction`; sem `category`, vale a da última vez no mesmo lugar ou uma pelo nome |
| `listar` | `{month?}` (`AAAA-MM`; vazio = mês atual) | `Transaction[]` |
| `resumo` | `{month?}` | `{month, income_cents, expense_cents, balance_cents, categories: [{category, total_cents}]}` |
| `buscar` | `{text?, start?, end?, kind? = "expense"}` (meses; vazio = os últimos 12) | `Found`: `{text, category, kind, start, end, total_cents, count, refunds_cents, average_cents, months: [{month, total_cents}], places: [{name, count, total_cents}], biggest, items}` |
| `categorias` | `{}` | `string[]` |
| `editar` | `{id, description?, amount?, kind?, category?, date?}` | `Transaction` |
| `remover` | `{id}` | `Transaction` (como estava antes de apagar) |

Em `buscar`, um `text` igual ao nome de uma categoria soma só ela (`category` vem preenchida). Senão, valem as palavras da
descrição: as de até 3 letras precisam ser iguais, e as outras, o começo de uma palavra. `average_cents` usa só meses
completos e é `null` com menos de dois. `refunds_cents` são os estornos do cartão, fora do total. `items` traz até 100, e o
total conta todos. O período vai até dez anos.

## Módulo `avisos`

O servidor confere os avisos a cada 20 s (só em produção, ou com `JARVIS_NOTICES=true`).

| Ação | Corpo | `data` |
|---|---|---|
| `resumo` | `{}` | `{date, events: Event[], overdue: Task[], today: Task[], mode, habits: string[], bills: Bill[], coming: [{title, date}], daily_cents, spent_yesterday_cents, month_expense_cents, month_balance_cents}`. `coming`: provas e entregas em 7 dias; `daily_cents`: previsto, `null` sem renda fixa |
| `configuracao` | `{}` | `{summary_time, evening_time, review_time}`: `HH:MM`, ou `null` se desligado. Só o resumo nasce ligado (`08:00`) |
| `configurar` | `{summary_time?, evening_time?, review_time?}` (só os enviados mudam; `null` desliga) | a configuração nova |
| `desligar` | `{}` | desliga só o resumo do dia; devolve a configuração |
| `listar` | `{}` | os 20 últimos: `{id, title, text, created_at, sent_at}[]` |
| `testar` | `{}` | `null`; mostra um aviso agora |

`sent_at` preenchido quer dizer "entregue ao macOS". Se as notificações do Jarvis estiverem
bloqueadas nos Ajustes, o servidor não tem como saber.

## Módulo `rotina`

Um **modo** é um conjunto de linhas; cada linha é um hábito com meta ou um compromisso com título.
O modo de um dia é, nesta ordem: o escolhido à mão, o dos feriados, o ligado a
um compromisso da agenda, a regra de período mais curto, a regra sem
período, o modo padrão.

| Ação | Corpo | `data` |
|---|---|---|
| `dia` | `{date?}` | `DayPlan` |
| `semana` | `{date?}` | `Week`: os 7 dias (de segunda a domingo), os hábitos e o Norte |
| `registrar` | `{habit, amount?, minimum? = false, date?}` | `DayPlan`; **soma** ao que já havia |
| `corrigir` | `{habit, amount, date?}` | `DayPlan`; define o total do dia, `0` apaga |
| `desfazer_registro` | `{habit_id, date, before, after}` | `DayPlan`; volta a `before` só se o dia ainda está em `after` (400 se mudou). Fora da IA |
| `modo` | `{mode, date?, until?}` | `DayPlan` do primeiro dia |
| `modo_automatico` | `{date?, until?}` | `DayPlan`; desfaz a escolha à mão |
| `configuracao` | `{}` | `RoutineConfig`: `{north, modes, habits, rules, links: [{name, mode_id}], holiday_mode_id}` |
| `ligar_agenda` | `{title, mode_id}` (`null` desliga) | `RoutineConfig`; vale pelo nome do compromisso |
| `modo_feriado` | `{mode_id}` (`null` desliga) | `RoutineConfig` |
| `norte` | `{text}` | `RoutineConfig` |
| `salvar_habito`, `salvar_modo`, `salvar_regra` | sem `id` cria; com `id` troca tudo | `RoutineConfig` |
| `novo_habito` | `{name, amount?, unit?, per_week?}` (`amount` sem `unit` são minutos; pede ok) | `RoutineConfig`; cria o hábito e o põe no modo padrão |
| `meta` | `{habit, amount?, per_week?}` (só os enviados mudam; pede ok) | `RoutineConfig`; troca a meta de sempre, e deixa os modos em que ela é menor |
| `lembrar` | `{habit, time?}` (vazio = parar) | `RoutineConfig`; avisa a essa hora, até 2 h depois, se o dia pede o hábito e ele não foi feito |
| `arquivar_habito`, `remover_modo`, `remover_regra` | `{id}` | `RoutineConfig` |

- `habit` e `mode` aceitam o nome (sem ligar para acento) ou o id em texto (`"3"`, `"#3"`).
- `unit` ∈ `check | minutes | pages`. `level` ∈ `none | started | kept | full`: `kept` é o mínimo
  do modo cumprido. Sem mínimo definido, qualquer quantidade mantém o hábito.
- Sem `amount`, `registrar` completa a meta (ou o mínimo) e não faz nada se ela já foi cumprida.
- A meta é copiada junto com o registro: mudar um modo não reescreve o passado.
- `optional: true`: a meta da semana já foi cumprida em outros dias; hoje é bônus.
- `weekdays`: `0` = segunda. As horas do Norte somam os hábitos com `north: true`.

## Módulo `mac`

Precisa do programa `jarvis-mac` (`JARVIS_MAC_BIN`). Sem ele, as ações respondem 400 e a IA não as vê.

| Ação | Corpo | Para quê |
|---|---|---|
| `abrir` | `{app}` | abre um aplicativo da lista permitida; fora dela, 400 |
| `apps` | `{}` | a lista permitida |
| `volume` | `{level?, muted?}` | sem campos, só mostra |
| `bateria` | `{}` | carga e se está na tomada |

## Conversa

`Turn`: `{id, user_text, reply, actions, proposals, created_at}`.

- `actions`: o que o servidor **executou** nesta resposta: `{module, action, ok, message}`.
- `proposals`: o que espera a pessoa: `{id, module, action, title, target, changes, status, result}`,
  com `status` ∈ `pending | done | rejected | failed | expired`. Vencem em 24 h.
- Aprovar executa exatamente o que foi mostrado. Responder duas vezes é 400.
- "Sim" ou "não" sozinho, com uma única proposta aberta na última resposta, vale como tocar no cartão.
- Com `spoken: true`, um "sim" **não** aprova: a proposta segue pendente. A resposta vem em uma ou duas frases, para ser lida em voz alta.
- `transcribe` com `text` vazio quer dizer que não havia fala. O áudio não é guardado.
- Sem `JARVIS_AI_MODEL`, `enabled` é `false` e perguntar é 400. IA fora do ar também é 400.

## Rotas fora de `/api`

Em produção (`JARVIS_ENV=production`), a mesma porta serve o app web compilado. Uma navegação
do navegador (`Accept: text/html`) para um caminho desconhecido recebe o `index.html` (SPA).
Um caminho desconhecido dentro de `/api` sempre responde **404 em JSON**.

## Módulo `revisao`

Semanas são identificadas pela segunda-feira. `date` aceita qualquer dia da semana.

| Ação | Corpo | `data` |
|---|---|---|
| `hoje` | `{}` | `{note, focus, review_week, usual}`: `usual` são os hábitos que já vêm marcados ao fechar o dia; `review_week` só existe no domingo e na segunda, até a revisão ser salva |
| `anotar` | `{text, date? = hoje}` | `{date, text}`; acrescenta ao diário do dia |
| `fechar_dia` | `{date?, text?, habits? = []}` | como `hoje`; no dia dado (vazio = hoje), registra a meta dos hábitos (ids) e a nota, tudo ou nada |
| `salvar_dia` | `{text, date? = hoje}` | como `hoje`; troca a nota (vazio apaga) |
| `semana` | `{date? = hoje}` | `{week, kept, kept_before, north_before, ongoing, facts, facts_before, notes, learnings, next_days, next_events, learned, focus, done_at}` |
| `salvar_semana` | `{date?, learned?, focus?}` | como `semana` |
| `historico` | `{}` | `{week, learned, focus, done_at}[]`, da mais nova para a mais antiga |

`facts` e `facts_before` (a semana anterior): `{spent_cents, categories, tasks_done, workouts}`. `ongoing`: a semana ainda não acabou.

## Módulo `treino`

Só leitura do backup JSON do GymApp (formatos 1 a 3). O id do treino é o de lá.

| Ação | Corpo | `data` |
|---|---|---|
| `resumo` | `{}` | `{habit_id, imported_at, exported_at, total, recent, weeks, weight_g, weight_date, weight_change_g}` |
| `importar` | `{backup}` (o arquivo inteiro) | como `resumo`; importar de novo não duplica |
| `ligar_habito` | `{habit_id}` (`null` desliga) | como `resumo`; vale também para os treinos já importados |

## Módulo `faturas`

Lê o arquivo que o banco exporta (CSV, XLSX, OFX ou PDF sem senha). `content` é o arquivo em base64 (até 8 MB); nada dele fica guardado além
das linhas. Uma fatura é única por cartão e vencimento. Se mais da metade das linhas já está
em outra fatura, `importar` é 400: é o mesmo arquivo com outro cartão ou vencimento.

| Ação | Args | Devolve |
|---|---|---|
| `resumo` | `{month?, statement?}` (`month` = mês do vencimento; padrão: a mais nova) | faturas, a escolhida, próximos meses (previsão), parcelamentos e avisos |
| `ler` | `{name, content, card?, due_date?, is_card?}` | prévia, sem gravar nada; `account: true` = o arquivo parece o extrato da conta: use `extrato.ler`, ou mande `is_card: true` se for mesmo fatura |
| `importar` | `{name, content, card, due_date, remind?, is_card?, bank_total?}` | como `resumo`; repetir atualiza só a diferença |
| `classificar` | `{merchant, category}` (`null` = não é gasto) | como `resumo`; vale para todas as faturas |
| `corrigir_total` | `{id, amount}` (`null` = a soma do arquivo) | como `resumo`; o gasto não muda |
| `remover` | `{id}` | como `resumo`; apaga também os lançamentos que a fatura criou |

Tipos de linha (`kind`): `purchase`, `refund` e `fee` contam como gasto; `loan` (dinheiro adiantado),
`aside` (a pessoa disse que não é dela), `previous` e `payment` ficam fora. As parcelas de `aside` também não entram
nos próximos meses, e o estorno acompanha o lugar.

`total_cents` é o que há para pagar: tudo menos `previous` e `payment`, ou o valor de `corrigir_total`. `counted_cents` é sempre a
soma do arquivo, e `pending_cents` é o que ele diz que ficou do mês anterior, fora do total.
Num PDF, `stated_cents` da prévia é o total escrito na fatura (`null` = não achado). `importar` compara a soma com `bank_total` ou, sem ele, com o
total escrito: fica o do banco, e `checked` vira `true`. `corrigir_total` faz o mesmo depois. Se as linhas mudam num novo arquivo, `checked` volta a
`false`. `clues` são frases que explicam a diferença; vazio = nenhuma linha explica.

## Módulo `salario`

Do bruto ao líquido. Tudo é estimativa, menos `actual_cents`; nada vira lançamento.

| Ação | Args | Devolve |
|---|---|---|
| `ver` | `{month?}` | `{current, paid, fixed_income, pension_plan}`; `current: null` = falta informar o bruto |
| `definir` | `{gross?, weekly_hours?, taxed?, dependents?, pension_percent? ou pension?, other?, pays_extra?, extra_rate?, from_month?}` | como `ver`; só os campos enviados mudam, e valem desse mês em diante. Na primeira vez, `gross` e `weekly_hours` são obrigatórios |
| `mes` | `{month?, worked?, expected?, special?, actual?}` | como `ver`; `null` volta ao cálculo automático |
| `simular` | como `definir`, com `gross` e `weekly_hours` | o mês calculado, sem guardar nada |
| `receita` | como `definir`, mais `{day, name? = "Salário", category?, bill?}` | como `ver`; guarda o salário e cria a receita fixa com o líquido, ou atualiza a `bill`. Não é ferramenta da IA |
| `holerite` | como `definir`, mais `{month?, actual?}` | como `ver`; guarda o combinado e o que caiu no mês, de uma vez. Não é ferramenta da IA |

`fixed_income` é a receita ligada por `receita`; sem ligação, a que tem "salário" no nome. `pension_plan` é o aporte automático da
previdência, quando há exatamente uma.

Horas entram como `168`, `"168:30"`, `"168h30"` ou `"168,5"`. `special` são as de domingo ou feriado, dentro das feitas. `table_year` é o
ano das tabelas de INSS e imposto usadas.

## Módulo `extrato`

O extrato da conta corrente, em CSV, XLSX ou OFX. `content` como em `faturas`. Nenhuma ação é ferramenta da IA.

| Ação | Args | Devolve |
|---|---|---|
| `listar` | `{}` | `{id, account, first_day, last_day, imported_at, income_cents, expense_cents, count}[]` |
| `ler` | `{name, content}` | `{account, first_day, last_day, lines, skipped}`, sem gravar nada |
| `importar` | `{name, content, account, flip?, apart?}` | como `listar`; `flip` = os `index` que contam ao contrário do sugerido; `apart` = os `known` ou `guessed` que não são a mesma coisa |
| `remover` | `{id}` | como `listar`; apaga só os lançamentos que o extrato criou |

- `kind`: só `counts` entra em Dinheiro. `card` (pagamento de fatura), `saved` (aplicação ou resgate) e `own` (entre
  contas da pessoa) ficam fora. Uma troca feita com `flip` vale para as próximas vezes, no mesmo lugar e sentido, se a linha diz com quem foi.
- `state`: `new`; `known` = a pessoa já tinha lançado (mesmo valor, até 3 dias de diferença, ou a conta fixa já paga), e a
  linha se liga a esse lançamento; `imported` = veio num extrato anterior dessa conta e não entra de novo, mesmo que o
  lançamento tenha sido apagado. `guessed: true` = parece o mesmo período com outro
  nome de arquivo ou em outro formato (dia, valor e nome).
- Linhas de saldo são ignoradas. O que ainda vai acontecer, ou não tem data que se entenda, vai para `skipped`.

## Módulo `investimentos`

Taxas entram em por cento (`110`, `"12,5%"`) e saem em centésimos de por cento (`11000`, `1250`). `kind`:
`cdi` (% do CDI), `fixed` (% por ano), `pension` (previdência), `other` (sem taxa combinada). `investment`
aceita o nome, parte dele ou o número. Todas devolvem a carteira, como `resumo`.

| Ação | Args | O que faz |
|---|---|---|
| `resumo` | `{}` | `{investments, total_cents, pension_cents, own_cents, company_cents, withdrawn_cents, earned_cents, cdi, cdi_date, projections, ...}` |
| `novo` | `{name, kind? = cdi, rate?, balance, invested?, taxed? = true, note?}` | `rate` é obrigatória em `cdi` e `fixed` |
| `movimentar` | `{investment, amount, kind? = own, date?}` (`own`, `company`, `withdraw`) | registra o que entrou ou saiu |
| `atualizar` | `{investment, balance` ou `earned, date?}` | o saldo real: a estimativa recomeça dele |
| `editar` | `{id, name, kind, rate, taxed, note}` | |
| `corrigir_movimento` | `{investment, amount, move?}` (sem `move`, o último aporte ou retirada) | troca o valor de um movimento e mantém o dia; pede ok |
| `aporte_mensal` | `{investment, own, company?, day}` | o mesmo que `aporte_automatico`, pelo nome; sem `company`, o da empresa fica como está; pede ok |
| `aporte_automatico` | `{id, own, company? = 0, day}` | vale daqui para a frente; zero nos dois desliga |
| `remover_movimento`, `remover` | `{id}` | |
| `definir_cdi` | `{rate}` | para quando o Banco Central não responde |
| `juros` | `{}` | devolve `{items, month_cents, months, cdi, inflation, inflation_month}`, sem mudar nada |

Em `juros`, as taxas são por ano, em centésimos de por cento, e tudo é estimativa na taxa de hoje. `yearly_net` tira 15% de imposto (mais de
2 anos) e é `null` na previdência, que depende do plano. `year_gap_cents` compara com 100% do CDI, também sem o imposto. `months` é o que
rendeu em cada mês; um saldo real corrige o mês em que foi informado.

`estimated` diz se parte do valor é estimativa; `real_rate` é quanto do CDI rendeu entre os saldos
informados; `net_cents` desconta o imposto de renda, sem IOF. Investir não cria lançamento em `financas`.

## Módulo `foco`

Um tempo para uma coisa só, um de cada vez. Quem começa e termina é a pessoa; se ela não terminar, ele acaba na hora
combinada, o módulo `avisos` conta e os minutos entram no hábito, no dia em que começou.

| Ação | Args | `data` |
|---|---|---|
| `agora` | `{}` | `{current}`: `{id, title, habit_id, minutes, started_at, ends_at, done}` ou `null` |
| `comecar` | `{habit?, title?, minutes?}` (5 a 180; vazio = o que falta para a meta, ou 50) | `{current}`; 400 se já há um |
| `terminar` | `{}` | o foco, com `done` = minutos inteiros que passaram |
| `descartar` | `{}` | o foco; nada é anotado |

## Módulo `sugestoes`

Regras simples, sem IA, em `modules/suggestions/offers.py` (o dia) e `money.py` (o dinheiro). Nada muda antes de `aceitar`.

| Ação | Corpo | `data` |
|---|---|---|
| `listar` | `{}` | até 3 `{key, title, detail, accept, link}`; `accept` é o texto do botão; com `link`, o botão só abre essa tela |
| `aceitar` | `{key}` | `{left, can_undo}`; executa os mesmos comandos das telas, todos ou nenhum |
| `desfazer` | `{key}` | `{left, can_undo}`; desfaz uma aceita (ela volta depois de 7 dias) ou traz de volta uma dispensada |
| `dispensar` | `{key, forever? = false}` | `{left, can_undo}`; sem `forever`, volta depois de 7 dias |

Uma prova ou entrega nos próximos 10 dias, na agenda ou nas tarefas, vira a oferta de até três blocos de 50
minutos em dias espaçados, nas horas livres (nos dias úteis, depois das 18h). O título decide: "prova", "TCC" e
"entregar trabalho" bastam; "entrega", "avaliação", "exame" e "projeto" só valem com uma matéria da agenda ou uma
palavra de faculdade junto. Um hábito de algumas vezes por semana, sem hora na rotina nem na agenda, vira a oferta `week`: os dias que
faltam, um por dia, como compromissos. `desfazer` não apaga um bloco já feito nem
mexe no prazo que a pessoa mudou depois de aceitar.

## Módulo `plano`

| Ação | Corpo | `data` |
|---|---|---|
| `dia` | `{date? = hoje}` | `{date, slots, left}`; não grava nada |
| `marcar` | `{date, slots: [{kind, id, title, start, end}]}` | `{marked, skipped, undo}`; tudo ou nada. A tarefa ganha a hora (e o dia, se era outro); o hábito vira compromisso. Fica de fora o que mudou desde a proposta ou já passou |
| `desmarcar` | o `undo` de `marcar` ou de `marcar_estudos` | `null`; devolve o prazo de antes, tira os compromissos e as tarefas criadas |
| `estudos` | `{week? = próximos 7 dias, subjects? = provas, entregas e aulas da agenda}` | `{start, end, minutes, sessions: [{title, reason, date, start}], ready, left}`; não grava nada |
| `marcar_estudos` | `{sessions: [{title, date, start}]}` | `{marked, skipped, undo}`; uma tarefa com hora por sessão, tudo ou nada |

Na conversa, `dia` e `estudos` trazem junto um cartão que marca aquela proposta (`Module.follow_up`).

Estudos: prova pede três sessões, entrega duas, matéria sem data uma; no máximo uma por dia e cinco por semana, sempre antes da data. O que já
está marcado (`ready`) conta. Uma prova até 10 dias depois da semana já entra nela.

`Slot`: `{start, end, title, note, kind, id, proposed}`, com `kind` ∈ `event | routine | habit | task`.
`proposed: true` é o que o Jarvis encaixou; `left` são os títulos que não couberam. Tarefas sem hora ocupam 30
minutos, no máximo seis por dia. Um hábito em minutos entra inteiro ou, se não der, com ao menos o mínimo.

## Módulo `inicio`

`Setup`: `{steps: [{key, title, detail, state}], left, hidden}`, com `key` ∈ `routine | income | bills | classes |
reserve | statement | investments` e `state` ∈ `todo | done | skipped`. `done` sai dos dados, não de um toque.

| Ação | Corpo | `data` |
|---|---|---|
| `passos` | `{}` | `Setup` |
| `pular` | `{key, skip? = true}` | `Setup` |
| `esconder` | `{hide? = true}` | `Setup`; só tira o cartão de Hoje |
| `montar_rotina` | `{wake?, sleep?, work_start?, work_end?, habits: [{name, unit?, target?, min_target?, weekly_target?, north?, where?}]}` | `Setup` |

`where` ∈ `all | weekdays | weekend`. `montar_rotina` preenche todos os modos de uma vez, ou nenhum, e recusa quem
já tem uma rotina. Em Aula, Viagem e Caótico a meta é o mínimo do hábito. Um
hábito de mesmo nome é atualizado. Um turno que passa da meia-noite vira dois trechos; mais de 14 horas é recusado.
`classes` só fica pronto com uma aula semanal com data de fim, ou com um calendário assinado.

## Módulo `previsao`

| Ação | Corpo | `data` |
|---|---|---|
| `sobra` | `{price? = null, installments? = 1}` (1 a 24) | `Outlook`; não grava nada |

`Outlook.months`: `{month, income_cents, bills_cents, spent_cents, usual_cents, installments_cents, left_cents,
purchase_cents, after_cents}`, a partir do mês atual. São 3 meses, ou mais se a compra tiver mais parcelas.
`verdict` ∈ `fits | tight | short | unknown`, ou `null` sem `price`. `tight`: sobra menos de 10% da renda.
`unknown`: não se sabe quanto entra. `saved_by` e `split_in` só vêm com `short`. `notes: string[]` diz o que foi
suposto, em frases prontas para a tela.

- Uma conta fixa conta no mês dela, mesmo se foi paga nos últimos dias do anterior.
- Uma conta cadastrada depois do vencimento vale a partir do mês seguinte, mas a previsão já a conta neste.
- `usual_cents`: média do dia a dia em até 3 meses completos, sem contas fixas nem parcelas. No mês atual, só a
  parte dos dias que faltam. O primeiro mês só entra se os lançamentos começam até o dia 5; um mês que a última fatura
  não cobre fica de fora.
- Um estorno abate dos gastos; não é renda.
- `installments_cents`: a parcela da fatura que vence em fevereiro conta em janeiro, quando a compra é lançada.
- Não entram: aportes em investimentos, juros do parcelamento e o saldo da conta no banco.

## Módulo `mes`

| Ação | Corpo | `data` |
|---|---|---|
| `resumo` | `{month?}` (AAAA-MM; vazio = o atual, ou o que fechou, até o dia 7) | `MonthReport`; não grava nada |

`MonthReport`: `{month, partial, income_cents, expense_cents, saved_percent, usual_expense_cents, usual_months,
categories: [{category, total_cents, usual_cents}], places: [{name, total_cents, count}], fees_cents, kept_limits,
limits, invested_cents, company_cents, earned_cents, habits: [{name, days, before}], north_minutes, north_before,
workouts, tasks_done, learnings, diary_days, ideas: [{category, total_cents, usual_cents, limit_cents}], empty}`.

- `partial`: o mês ainda não acabou. Sem `usual_*` nem `ideas`: comparar meio mês com meses inteiros seria injusto.
- O normal é a média de até 3 meses completos antes daquele, e só vale com 2 ou mais.
- `places`: fora o que é de uma conta fixa. `ideas`: categorias sem limite, 30% e R$ 50 acima do normal; no máximo duas.
- `invested_cents` não conta o saldo de um investimento cadastrado no próprio mês. `earned_cents` é uma estimativa.

## Módulo `atividade`

O registro do que mudou. Uma linha por ação que deu certo e não é só consulta; uma ação que chama outras conta uma vez. Fica por um ano.
Não é ferramenta da IA.

| Ação | Args | Devolve |
|---|---|---|
| `listar` | `{limit? = 50, before?, source?}` | `{id, at, source, module, action, summary}[]`, do mais novo para o mais antigo; `before` = continua a partir deste `id` |

`source`: `screen`, `chat`, `terminal`, `shortcut` (com o token) ou `auto` (segundo plano). Em `memoria` e `revisao`, `summary` diz só o que foi
feito, sem o texto da pessoa.

## Módulo `tela`

Os blocos a mais em Meu dia. Sem escolha, a lista é vazia. Não é ferramenta da IA.

| Ação | Args | Devolve |
|---|---|---|
| `ver` | `{}` | `{blocks}`, na ordem |
| `guardar` | `{blocks}` (cada um uma vez; troca a lista inteira) | `{blocks}` |

Blocos: `habits`, `agenda`, `north`, `recall`, `categories`, `months`, `investments`, `freedom`, `goals`.

## Módulo `entrada`

Uma pasta do computador (`JARVIS_INBOX_DIR`; em produção, `~/Jarvis-entrada`). Só arquivos comuns, sem atalhos
e parados há 5 segundos. Backups do GymApp (`.json`) são importados sozinhos, em segundo plano.

| Ação | Corpo | `data` |
|---|---|---|
| `listar` | `{}` | `{name, size_bytes, arrived_at}[]`: as faturas, os extratos e os holerites (`.csv`, `.xlsx`, `.ofx`, `.pdf`) que esperam |
| `abrir` | `{name}` | `{name, content}`, com `content` em base64 |
| `guardar` | `{name}` | como `listar`; move o arquivo para `Lidos` |
| `reconhecer` | `{content, password?}` | `{kind, content, page}`: o PDF sem senha e a primeira página em PNG, os dois em base64. `kind`: `payslip`, `card`, `account`, `receipt`, `scan` (só imagem) ou `locked` (falta a senha; `content` e `page` vazios). Senha errada é 400. Nada é gravado. Não é ferramenta da IA |

## Módulo `planejamento`

`Bill`: `{id, name, kind, amount_cents, category, day, month, due_date, paid_cents, on_card,
transaction_id, lookalike}`; `paid_cents` `null` = em aberto. `lookalike` é `{id, description, amount_cents}`: um
lançamento do mesmo valor com outro nome, até 10 dias do vencimento, que vale confirmar com `ligar_pagamento`. Também conta como pagamento um lançamento do mês com o
mesmo nome, com um nome já confirmado por `ligar_pagamento` (entre metade e o dobro do valor) ou com um nome
parecido e valor até 10% diferente. Cada lançamento paga uma conta só.
Valores entram em reais e saem em centavos, como em `financas`.

| Ação | Corpo | `data` |
|---|---|---|
| `panorama` | `{month?}` | `{month, expense_cents, before_cents, open_expense_cents, open_income_cents, budgets, bills, months, freedom}` |
| `em_aberto` | `{}` | `Bill[]`: gastos que vencem em até 3 dias ou venceram há até 15 |
| `nova_conta` | `{name, amount, day, kind? = "expense", category?, on_card? = false}` | como `panorama`; sem `category`, escolhe pelo nome; se o dia já passou, vale a partir do mês seguinte |
| `mudar_conta` | `{bill, amount?, day?}` (nome ou número; só os enviados mudam) | como `panorama`; pede ok |
| `editar_conta` | `{id, name, amount, day, kind?, category?, on_card?}` | como `panorama` |
| `encerrar_conta` | `{bill}` (nome ou número) | como `panorama` |
| `pagar_conta` | `{bill, amount?, date? = hoje, month?}` | como `panorama`; cria o lançamento |
| `ligar_pagamento` | `{bill, transaction_id}` | como `panorama`; o lançamento que já existe paga a conta, e o nome dele fica lembrado |
| `apagar_conta` | `{bill}` | como `panorama`; só uma conta que nunca foi paga. Fora da IA |
| `desfazer_pagamento` | `{bill, month? = atual}` | como `panorama`; só apaga o lançamento se ele nasceu de `pagar_conta` e não está em nenhuma fatura |
| `definir_orcamento` | `{category, limit}` (`null` tira) | como `panorama` |
| `atualizar_liberdade` | `{reserve?, goal_months?, monthly_cost?}` (só os enviados mudam) | como `panorama` |
| `desfazer_reserva` | `{date}`; tira o valor anotado nesse dia e volta o anterior | como `panorama` |

`open_*` são previsões e `freedom.months_to_goal` é uma projeção. Nunca entram nos totais.

## Módulo `aprendizado`

`Note`: `{id, kind, title, body, tags, date, next_recall}`, com `kind` ∈ `insight | guide`.
`tags` aceita lista ou texto (`"sql, python"`).

| Ação | Corpo | `data` |
|---|---|---|
| `anotar` | `{title, body?, tags?}` | `Note` |
| `salvar` | `{id?, title, body?, tags?, kind?, recall? = true, checked? = false}` | `Note` |
| `buscar` | `{text?, tag?}` | `{notes, tags, total}`; até 100, as que têm mais palavras primeiro |
| `remover` | `{id}` | `Note` (como estava) |
| `relembrar` | `{}` | `Note[]` com zero ou uma nota |
| `relembrei` | `{id, remembered}` | `Note` com a próxima data |

Texto que parece dado da empresa ou segredo é 400, a não ser em `salvar` com `checked: true`.

## Módulo `metas`

`Goal`: `{id, title, why, measure, unit, follows, investment_id, habit, habit_unit, source, due, started, done_on, current, target,
percent, reached, estimated, current_text, target_text, left_text, needed_text, pace_days, forecast, steps, entries}`.

- `measure` ∈ `steps | money | habit | number`; não muda depois de criada.
- `current` e `target` são centavos em `money`, centésimos em `number`, e minutos, páginas ou vezes em `habit`. Os campos `*_text` já
  trazem a unidade. `current` `null` = ainda não há o que medir.
- `follows` ∈ `noted | reserve | invested`, só em `money`. Com `invested`, `investment_id` `null` = o total.
- `forecast` é PROJEÇÃO, no ritmo dos últimos `pace_days` dias (de 14 a 90). `estimated` = parte do valor é rendimento estimado.
- `steps`: `[{task_id, title, due_date, done}]`. `entries`: `[{id, date, text, added}]`, as 12 últimas.

`goal` aceita o nome, um pedaço dele ou o número. `target`, `current`, `added` e `total` vêm em reais, no número, ou em horas, páginas ou
vezes do hábito.

| Ação | Corpo | `data` |
|---|---|---|
| `listar` | `{}` | `Goal[]`: as abertas, pelo prazo; depois as concluídas |
| `criar` | `{title, measure, target?, unit?, current?, habit?, follows? = noted, due?, why?}` | `Goal` |
| `salvar` | como `criar`, com `{id?, investment_id?}`; troca todos os campos | `Goal` |
| `anotar` | `{goal, added}` ou `{goal, total}`, com `date? = hoje` | `{goal: Goal, entry_id}` |
| `desanotar` | `{id}` de uma anotação | `Goal` |
| `passo` | `{goal, title, due_date?}`; cria a tarefa | `{goal: Goal, task_id}` |
| `mudar` | `{goal, title?, target?, due?, done?}` (só os enviados mudam) | `Goal` |
| `remover` | `{goal}`; as tarefas ficam | `Goal` (como estava) |
| `historico` | `{goal}` | `Series` (ver `evolucao`), do primeiro registro até hoje, com `target`. Fora da IA |

## Módulo `evolucao`

| Ação | Corpo | `data` |
|---|---|---|
| `ver` | `{period? = quarter}`, com `period` ∈ `quarter` (13 semanas), `half` (26 semanas), `year` (12 meses) | `{period, start, end, series: Series[]}` |

`Series`: `{key, title, form, unit, points, notes, target}`. `key` ∈ `invested | reserve | habit-<id> | tasks | learnings`; uma série sem
nenhum registro no período não vem.

- `form`: `line` = quanto havia no fim do intervalo; `bars` = quanto foi feito nele.
- `points`: `[{start, end, value, text, estimated, open}]`. `value` `null` = antes do primeiro registro, e não zero. `estimated` = parte do
  valor é rendimento estimado. `open` = o intervalo ainda não acabou.
- `unit` ∈ `money | minutes | amount | hundredths` só serve ao eixo; `text` já traz o valor escrito.
- `notes`: frases com as contas prontas (médias, quanto foi posto e quanto rendeu). `target` `null` = sem alvo.

## Módulo `agenda`

`Event`: `{key, id, title, date, start_time, end_time, place, weekly, yearly, until, source, skipped, missed}`, uma
entrada por dia; `skipped` = neste dia não acontece; `missed` = teve, e a pessoa faltou. `id` `null` = veio de um calendário assinado (`source`) e só se lê. `start_time` `null` = o dia
todo.

| Ação | Corpo | `data` |
|---|---|---|
| `ver` | `{start? = hoje, days? = 7, text? = ""}` (até 62). Com `text`, procura pelo nome em qualquer data, até 10, um por compromisso | `{start, end, events, holidays: [{date, name}], feeds: [{name, fetched_at, error}]}` |
| `criar` | `{title, date, start_time?, end_time?, place?, weekly? = false, yearly? = false, until?}`; `weekly` ou `yearly`, nunca os dois | `Event`; num anual, o próximo dia |
| `editar` | `{id, ...}` (só os enviados mudam; numa repetição, muda todas as vezes) | `Event` |
| `remover` | `{id}` | `Event` (como estava) |
| `pular`, `voltar` | `{id, date}` (só para os semanais) | `Event`; as outras semanas não mudam |
| `faltar` | `{title, date? = a última aula que já começou, missed? = true}`; `title` aceita nome ou número | `Attendance` |
| `faltas` | `{}` | `Attendance[]`: aulas semanais com fim marcado, ou com alguma falta |
| `atualizar` | `{}` | como `ver`; busca os calendários agora |

`Attendance`: `{title, missed, classes, limit, left}`. Conta em dias, juntando os horários de mesmo nome. Feriado
nacional e dia pulado não são dias de aula, e uma falta num dia pulado não conta. Aulas de um semestre encerrado
ficam de fora. `limit` é um quarto dos dias, para baixo; sem o fim da aula, `null`.

Um compromisso `yearly` volta no mesmo dia e mês, a partir do ano de `date`; 29 de fevereiro vira 28 quando não existe.
Até 10 dias antes de um aniversário, `sugestoes` oferece um lembrete, 3 dias antes dele.

Os calendários vêm de `JARVIS_CALENDARS` e são buscados a cada 15 minutos. O endereço nunca aparece
em resposta, erro ou log.

## Módulo `memoria`

O que a pessoa pediu para lembrar sobre ela. Só entra o que ela disse; os mais novos vão em cada conversa.

| Ação | Corpo | `data` |
|---|---|---|
| `guardar` | `{text}` (até 300 letras) | `Fact`: `{id, text, date}`. O mesmo texto não entra duas vezes |
| `listar` | `{text? = ""}` | `Fact[]`, do mais novo |
| `editar` | `{id, text}` | `Fact` |
| `esquecer` | `{id}` | `Fact` (como estava) |

Senha, PIN e número de cartão são recusados: as cópias de segurança não são cifradas.

## Módulo `busca`

`Hit`: `{kind, id, title, detail, date, time, amount_cents, done}`, com `kind` ∈
`task | event | money | fact | note | day | week`. `amount_cents` negativo é gasto. `id` `null` = um dia, uma
semana ou um evento de calendário assinado.

| Ação | Corpo | `data` |
|---|---|---|
| `tudo` | `{text}` | `Hit[]`: até 5 de cada tipo, com todas as palavras, sem diferenciar acento |

| `sentido` | `{text}` | `Hit[]`: até 5, do mais parecido ao menos, entre `task`, `fact`, `note`, `day`, `week` e `goal` |

A IA não usa `tudo`: ela já tem a busca de cada módulo. `sentido` ela usa, e lê na mensagem também os textos um pouco menos parecidos,
que não vêm em `data`. Sem o modelo da busca, `sentido` responde `ok` com a lista vazia e some da IA.
