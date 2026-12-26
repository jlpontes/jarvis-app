import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router'
import { RequireAuth } from '@/components/AppShell'
import { ToastProvider } from '@/components/Toast'
import { ApiError } from '@/api/client'
import { installUnauthorizedHandler } from '@/features/auth/session'
import { LoginPage } from '@/features/auth/LoginPage'
import { ConversationPage } from '@/features/assistant/ConversationPage'
import { FinancePage } from '@/features/finance/FinancePage'
import { AgendaPage } from '@/features/agenda/AgendaPage'
import { LearningPage } from '@/features/learning/LearningPage'
import { ReviewPage } from '@/features/review/ReviewPage'
import { RoutinePage } from '@/features/routine/RoutinePage'
import { RoutineSettingsPage } from '@/features/routine/RoutineSettingsPage'
import { TasksPage } from '@/features/tasks/TasksPage'
import { TrainingPage } from '@/features/training/TrainingPage'
import { TodayPage } from '@/features/today/TodayPage'

const queryClient = new QueryClient({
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
  return (
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <BrowserRouter>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route element={<RequireAuth />}>
              <Route path="/" element={<Navigate to="/hoje" replace />} />
              <Route path="/hoje" element={<TodayPage />} />
              <Route path="/conversa" element={<ConversationPage />} />
              <Route path="/rotina" element={<RoutinePage />} />
              <Route path="/rotina/ajustes" element={<RoutineSettingsPage />} />
              <Route path="/revisao" element={<ReviewPage />} />
              <Route path="/treino" element={<TrainingPage />} />
              <Route path="/agenda" element={<AgendaPage />} />
              <Route path="/aprendizado" element={<LearningPage />} />
              <Route path="/tarefas" element={<TasksPage />} />
              <Route path="/financas" element={<FinancePage />} />
              <Route path="*" element={<Navigate to="/hoje" replace />} />
            </Route>
          </Routes>
        </BrowserRouter>
      </ToastProvider>
    </QueryClientProvider>
  )
}
