import { render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { describe, expect, it, vi } from 'vitest';
import DfiaParser from './DfiaParser';

vi.mock('../api/axios', () => ({
    default: {
        get: vi.fn((url: string) => Promise.resolve({
            data: url.includes('stats') ? { total: 3, dfia_identified: 3, parsed: 0, failed: 0, review_required: 3, non_dfia: 0, duplicates: 0, import_items: 17, paused: false }
                : [{ id: 1, original_filename: 'a.pdf', relative_dir: '', status: 'REVIEW_REQUIRED', status_detail: '', classification: 'DFIA_TRANSFERABLE', classification_confidence: 0.68, licence_number: '2410042815', exporter_name: 'X', issue_date: null, expiry_date: null, item_count: 4, extraction_confidence: 0.4, page_count: 10 }],
        })),
        post: vi.fn(),
    },
}));

describe('DfiaParser', () => {
    it('shows stats and a row with review-required status', async () => {
        render(<QueryClientProvider client={new QueryClient()}><DfiaParser /></QueryClientProvider>);
        await waitFor(() => expect(screen.getByText('2410042815')).toBeTruthy());
        expect(screen.getAllByText('REVIEW_REQUIRED').length).toBeGreaterThan(0);
        expect(screen.getByText('17')).toBeTruthy();
    });
});
