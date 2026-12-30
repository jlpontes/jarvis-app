import { MutationCache, QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { lazy, useEffect, type ComponentType } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import { RequireAuth } from '@/components/AppShell'
import { ToastProvider } from '@/components/Toast'
import { ApiError } from '@/api/client'
import { installUnauthorizedHandler } from '@/features/auth/session'
import { LoginPage } from '@/features/auth/LoginPage'
import { TodayPage } from '@/features/today/TodayPage'

/** Meu dia abre na hora; as outras telas vêm à parte e já ficam prontas no primeiro descanso. */
const pages = {
  DayPage: () => import('@/features/today/DayPage').then((m) => m.DayPage),
  ConversationPage: () => import('@/features/assistant/ConversationPage').then((m) => m.ConversationPage),
  ActivityPage: () => import('@/features/activity/ActivityPage').then((m) => m.ActivityPage),
  CopyPage: () => import('@/features/copy/CopyPage').then((m) => m.CopyPage),
  DocumentPage: () => import('@/features/documents/DocumentPage').then((m) => m.DocumentPage),
  FinancePage: () => import('@/features/finance/FinancePage').then((m) => m.FinancePage),
  AccountsPage: () => import('@/features/accounts/AccountsPage').then((m) => m.AccountsPage),
  CardsPage: () => import('@/features/cards/CardsPage').then((m) => m.CardsPage),
  InvestmentsPage: () => import('@/features/investments/InvestmentsPage').then((m) => m.InvestmentsPage),
  EvolutionPage: () => import('@/features/evolution/EvolutionPage').then((m) => m.EvolutionPage),
  GoalsPage: () => import('@/features/goals/GoalsPage').then((m) => m.GoalsPage),
  AgendaPage: () => import('@/features/agenda/AgendaPage').then((m) => m.AgendaPage),
  LearningPage: () => import('@/features/learning/LearningPage').then((m) => m.LearningPage),
  SpendingPage: () => import('@/features/finance/SpendingPage').then((m) => m.SpendingPage),
  MonthPage: () => import('@/features/month/MonthPage').then((m) => m.MonthPage),
  MemoryPage: () => import('@/features/memory/MemoryPage').then((m) => m.MemoryPage),
  ReviewPage: () => import('@/features/review/ReviewPage').then((m) => m.ReviewPage),
  RoutinePage: () => import('@/features/routine/RoutinePage').then((m) => m.RoutinePage),
  RoutineSettingsPage: () => import('@/features/routine/RoutineSettingsPage').then((m) => m.RoutineSettingsPage),
  SalaryPage: () => import('@/features/payroll/SalaryPage').then((m) => m.SalaryPage),
  SetupPage: () => import('@/features/setup/SetupPage').then((m) => m.SetupPage),
  TasksPage: () => import('@/features/tasks/TasksPage').then((m) => m.TasksPage),
  TrainingPage: () => import('@/features/training/TrainingPage').then((m) => m.TrainingPage),
}
const load = (page: () => Promise<ComponentType>) => lazy(async () => ({ default: await page() }))
const DayPage = load(pages.DayPage)
const ConversationPage = load(pages.ConversationPage)
const ActivityPage = load(pages.ActivityPage)
const CopyPage = load(pages.CopyPage)
const DocumentPage = load(pages.DocumentPage)
const FinancePage = load(pages.FinancePage)
const AccountsPage = load(pages.AccountsPage)
const CardsPage = load(pages.CardsPage)
const InvestmentsPage = load(pages.InvestmentsPage)
const EvolutionPage = load(pages.EvolutionPage)
const GoalsPage = load(pages.GoalsPage)
const AgendaPage = load(pages.AgendaPage)
const LearningPage = load(pages.LearningPage)
const MonthPage = load(pages.MonthPage)
const SpendingPage = load(pages.SpendingPage)
const MemoryPage = load(pages.MemoryPage)
const ReviewPage = load(pages.ReviewPage)
const RoutinePage = load(pages.RoutinePage)
const RoutineSettingsPage = load(pages.RoutineSettingsPage)
const SalaryPage = load(pages.SalaryPage)
const SetupPage = load(pages.SetupPage)
const TasksPage = load(pages.TasksPage)
const TrainingPage = load(pages.TrainingPage)

function usePreloadPages() {
  useEffect(() => {
    const timer = window.setTimeout(() => {
      for (const page of Object.values(pages)) page().catch(() => {}) // sem rede: tenta de novo ao abrir
    }, 1500)
    return () => window.clearTimeout(timer)
  }, [])
}

const queryClient: QueryClient = new QueryClient({
  // Qualquer mudança pode resolver uma sugestão ou um primeiro passo, ou fazer uma meta andar.
  mutationCache: new MutationCache({
    onSuccess: () => void queryClient.invalidateQueries({ predicate: ({ queryKey }) => ['sugestoes', 'inicio', 'metas', 'evolucao'].includes(String(queryKey[0])) }),
  }),
  defaultOptions: {
    queries: {
      // Erro de regra ou de login não melhora tentando de novo; só falha de rede.
      retry: (count, error) => count < 2 && error instanceof ApiError && error.status === null,
      refetchOnWindowFocus: true,
    },
  },
})
installUnauthorizedHandler(queryClient)

export default function App() {
  usePreloadPages()
  return (
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route element={<RequireAuth />}>
              <Route path="/" element={<Navigate to="/hoje" replace />} />
              <Route path="/hoje" element={<TodayPage />} />
              <Route path="/dia" element={<DayPage />} />
              <Route path="/conversa" element={<ConversationPage />} />
              <Route path="/rotina" element={<RoutinePage />} />
              <Route path="/rotina/ajustes" element={<RoutineSettingsPage />} />
              <Route path="/revisao" element={<ReviewPage />} />
              <Route path="/gastos" element={<SpendingPage />} />
              <Route path="/mes" element={<MonthPage />} />
              <Route path="/treino" element={<TrainingPage />} />
              <Route path="/agenda" element={<AgendaPage />} />
              <Route path="/aprendizado" element={<LearningPage />} />
              <Route path="/memoria" element={<MemoryPage />} />
              <Route path="/arquivo" element={<DocumentPage />} />
              <Route path="/copia" element={<CopyPage />} />
              <Route path="/atividade" element={<ActivityPage />} />
              <Route path="/comecar" element={<SetupPage />} />
              <Route path="/evolucao" element={<EvolutionPage />} />
              <Route path="/metas" element={<GoalsPage />} />
              <Route path="/tarefas" element={<TasksPage />} />
              <Route path="/financas" element={<FinancePage />} />
              <Route path="/faturas" element={<CardsPage />} />
              <Route path="/extrato" element={<AccountsPage />} />
              <Route path="/salario" element={<SalaryPage />} />
              <Route path="/investimentos" element={<InvestmentsPage />} />
              <Route path="*" element={<Navigate to="/hoje" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </ToastProvider>
    </QueryClientProvider>
  )
}
