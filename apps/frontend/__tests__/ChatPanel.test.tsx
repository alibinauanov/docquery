import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { ChatPanel } from '@/components/ChatPanel';

// Mock dependencies
jest.mock('@/lib/api', () => ({
  withApi: (fn: any) => fn,
}));

jest.mock('@/hooks/useRealtimeSession', () => ({
  useRealtimeSession: jest.fn(() => ({ send: jest.fn() })),
}));

jest.mock('axios');

const mockChat = {
  id: 'test-chat-1',
  title: 'Test Chat',
  messages: [
    {
      id: '1',
      role: 'user' as const,
      content: 'Hello',
      ts: Date.now(),
    },
    {
      id: '2',
      role: 'assistant' as const,
      content: 'Hi there!',
      ts: Date.now(),
    },
  ],
  updatedAt: Date.now(),
  docIds: ['doc1'],
};

describe('ChatPanel', () => {
  const mockOnUpdateChat = jest.fn();
  const mockOnOpenFiles = jest.fn();

  beforeEach(() => {
    jest.clearAllMocks();
  });

  test('renders chat messages', () => {
    render(
      <ChatPanel
        token="test-token"
        chat={mockChat}
        selectedDocumentIds={['doc1']}
        sessionId="session1"
        onUpdateChat={mockOnUpdateChat}
        onOpenFiles={mockOnOpenFiles}
      />
    );

    expect(screen.getByText('Hello')).toBeInTheDocument();
    expect(screen.getByText('Hi there!')).toBeInTheDocument();
  });

  test('renders input field', () => {
    render(
      <ChatPanel
        token="test-token"
        chat={mockChat}
        selectedDocumentIds={['doc1']}
        sessionId="session1"
        onUpdateChat={mockOnUpdateChat}
        onOpenFiles={mockOnOpenFiles}
      />
    );

    const input = screen.getByPlaceholderText(/Например/i);
    expect(input).toBeInTheDocument();
  });

  test('input field can accept text', () => {
    render(
      <ChatPanel
        token="test-token"
        chat={mockChat}
        selectedDocumentIds={['doc1']}
        sessionId="session1"
        onUpdateChat={mockOnUpdateChat}
        onOpenFiles={mockOnOpenFiles}
      />
    );

    const input = screen.getByPlaceholderText(/Например/i) as HTMLInputElement;
    fireEvent.change(input, { target: { value: 'Test question' } });
    expect(input.value).toBe('Test question');
  });

  test('shows suggestions on focus', async () => {
    render(
      <ChatPanel
        token="test-token"
        chat={mockChat}
        selectedDocumentIds={['doc1']}
        sessionId="session1"
        onUpdateChat={mockOnUpdateChat}
        onOpenFiles={mockOnOpenFiles}
      />
    );

    const input = screen.getByPlaceholderText(/Например/i);
    fireEvent.focus(input);

    await waitFor(() => {
      expect(screen.getByText(/Сделай краткое резюме/i)).toBeInTheDocument();
    });
  });

  test('export button is present', () => {
    render(
      <ChatPanel
        token="test-token"
        chat={mockChat}
        selectedDocumentIds={['doc1']}
        sessionId="session1"
        onUpdateChat={mockOnUpdateChat}
        onOpenFiles={mockOnOpenFiles}
      />
    );

    const exportButton = screen.getByTitle(/Экспорт/i);
    expect(exportButton).toBeInTheDocument();
  });
});
