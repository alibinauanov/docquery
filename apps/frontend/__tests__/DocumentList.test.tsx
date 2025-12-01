import { render, screen } from '@testing-library/react';
import { DocumentList } from '@/components/DocumentList';

const mockDocuments = [
  {
    id: 'doc1',
    name: 'test.pdf',
    size: 1024,
    content_type: 'application/pdf',
    owner_id: 'user1',
    shared_with: [],
    created_at: new Date().toISOString(),
  },
  {
    id: 'doc2',
    name: 'report.pdf',
    size: 2048,
    content_type: 'application/pdf',
    owner_id: 'user1',
    shared_with: ['user2'],
    created_at: new Date().toISOString(),
  },
];

describe('DocumentList', () => {
  const mockOnSelect = jest.fn();
  const mockOnDelete = jest.fn();

  beforeEach(() => {
    jest.clearAllMocks();
  });

  test('renders document list', () => {
    render(
      <DocumentList
        documents={mockDocuments}
        selectedIds={[]}
        onSelect={mockOnSelect}
        onDelete={mockOnDelete}
      />
    );

    expect(screen.getByText('test.pdf')).toBeInTheDocument();
    expect(screen.getByText('report.pdf')).toBeInTheDocument();
  });

  test('displays shared indicator for shared documents', () => {
    render(
      <DocumentList
        documents={mockDocuments}
        selectedIds={[]}
        onSelect={mockOnSelect}
        onDelete={mockOnDelete}
      />
    );

    const sharedDocs = screen.queryAllByText(/shared/i);
    expect(sharedDocs.length).toBeGreaterThan(0);
  });

  test('renders empty state when no documents', () => {
    render(
      <DocumentList
        documents={[]}
        selectedIds={[]}
        onSelect={mockOnSelect}
        onDelete={mockOnDelete}
      />
    );

    expect(screen.getByText(/документы отсутствуют/i)).toBeInTheDocument();
  });
});
