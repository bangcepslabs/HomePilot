import { QueryClient } from "@tanstack/react-query";

export const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 4_000, gcTime: 5 * 60_000, refetchOnWindowFocus: true, retry: (count, error) => error instanceof Error && "status" in error && (error as { status: number }).status === 401 ? false : count < 2 },
  },
});
