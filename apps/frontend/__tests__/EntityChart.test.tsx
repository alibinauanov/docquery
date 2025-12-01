import { render, screen } from '@testing-library/react';
import { EntityChart, TableDataChart } from '@/components/EntityChart';

describe('EntityChart', () => {
  const mockData = {
    entities: ['Entity1', 'Entity2', 'Entity1', 'Entity3'],
    tables: ['Table data 1'],
    reasoning: 'Test reasoning',
  };

  test('renders bar chart by default', () => {
    render(<EntityChart data={mockData} />);
    
    // Chart component should be rendered
    expect(screen.getByText('Анализ:')).toBeInTheDocument();
    expect(screen.getByText('Test reasoning')).toBeInTheDocument();
  });

  test('shows empty state when no entities', () => {
    const emptyData = { entities: [], tables: [], reasoning: '' };
    render(<EntityChart data={emptyData} />);
    
    expect(screen.getByText(/Нет данных для визуализации/i)).toBeInTheDocument();
  });

  test('renders pie chart when type is pie', () => {
    render(<EntityChart data={mockData} type="pie" />);
    
    // Component should render without crashing
    const container = document.querySelector('.recharts-wrapper');
    expect(container).toBeTruthy();
  });
});

describe('TableDataChart', () => {
  test('renders table list', () => {
    const tables = ['Table 1', 'Table 2', 'Table 3'];
    render(<TableDataChart tables={tables} />);
    
    expect(screen.getByText('Табличные данные:')).toBeInTheDocument();
    expect(screen.getByText('Table 1')).toBeInTheDocument();
    expect(screen.getByText('Table 2')).toBeInTheDocument();
  });

  test('renders nothing when no tables', () => {
    const { container } = render(<TableDataChart tables={[]} />);
    
    expect(container.firstChild).toBeNull();
  });
});
