import React, { useState, useEffect } from 'react';
import { useCreatePortfolio } from '../../hooks/usePortfolios';
import { useNavigate } from 'react-router-dom';
import { useQueryClient } from '@tanstack/react-query';
import { XMarkIcon, ArrowPathIcon } from '@heroicons/react/24/outline';

interface CreatePortfolioModalProps {
    isOpen: boolean;
    onClose: () => void;
}

const CreatePortfolioModal: React.FC<CreatePortfolioModalProps> = ({ isOpen, onClose }) => {
    const [name, setName] = useState('');
    const queryClient = useQueryClient();
    const createPortfolioMutation = useCreatePortfolio();
    const navigate = useNavigate();

    useEffect(() => {
        if (!isOpen) return;
        const handleKeyDown = (e: KeyboardEvent) => {
            if (e.key === 'Escape') {
                e.preventDefault();
                onClose();
            }
        };
        document.addEventListener('keydown', handleKeyDown);
        return () => document.removeEventListener('keydown', handleKeyDown);
    }, [isOpen, onClose]);

    const handleSubmit = (e: React.FormEvent) => {
        e.preventDefault();
        if (name.trim()) {
            createPortfolioMutation.mutate({ name }, {
                onSuccess: async (data) => {
                    const newPortfolioId = data.id;
                    await queryClient.invalidateQueries({ queryKey: ['portfolios'] });
                    onClose();
                    setName('');
                    navigate(`/portfolios/${newPortfolioId}`);
                },
            });
        }
    };

    if (!isOpen) return null;

    return (
        <div className="modal-overlay">
            <div
                className="modal-content max-w-md"
                role="dialog"
                aria-modal="true"
                aria-labelledby="create-portfolio-modal-title"
            >
                <div className="modal-header">
                    <h2 id="create-portfolio-modal-title" className="text-2xl font-bold">Create New Portfolio</h2>
                    <button
                        aria-label="Close"
                        onClick={onClose}
                        className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-300 p-2 rounded-full hover:bg-gray-100 dark:hover:bg-gray-700 transition-colors"
                        disabled={createPortfolioMutation.isPending}
                    >
                        <XMarkIcon className="h-6 w-6" aria-hidden="true" />
                    </button>
                </div>
                <div className="p-6">
                    <form onSubmit={handleSubmit}>
                        <div className="form-group">
                            <label htmlFor="portfolio-name" className="form-label">
                                Portfolio Name
                            </label>
                            <input
                                id="portfolio-name"
                                type="text"
                                value={name}
                                onChange={(e) => setName(e.target.value)}
                                className="form-input"
                                required
                                disabled={createPortfolioMutation.isPending}
                                autoFocus
                            />
                        </div>
                        {createPortfolioMutation.isError && (
                            <div className="bg-red-100 border border-red-400 text-red-700 px-4 py-3 rounded relative mb-4" role="alert">
                                <span className="block sm:inline">Error: An unexpected error occurred.</span>
                            </div>
                        )}
                        <div className="flex items-center justify-end pt-4">
                            <button type="button" onClick={onClose} className="btn btn-secondary mr-2" disabled={createPortfolioMutation.isPending} >
                                Cancel
                            </button>
                            <button
                                type="submit"
                                className="btn btn-primary flex items-center gap-2"
                                disabled={createPortfolioMutation.isPending}
                                aria-busy={createPortfolioMutation.isPending}
                            >
                                {createPortfolioMutation.isPending && <ArrowPathIcon className="h-4 w-4 animate-spin" aria-hidden="true" />}
                                {createPortfolioMutation.isPending ? 'Creating...' : 'Create'}
                            </button>
                        </div>
                    </form>
                </div>
            </div>
        </div>
    );
};

export default CreatePortfolioModal;
