import React, { useState, useEffect, useMemo } from 'react';
import {
  X,
  Search,
  Sparkles,
  Compass,
  CheckCircle2,
  Loader2,
  AlertCircle,
  Briefcase
} from 'lucide-react';
import { api } from '../../api/client';
import { useAuth } from '../../context/AuthContext';

const EXAMPLE_CUSTOM_ROLES = [
  'AI Architect',
  'Robotics Engineer',
  'Machine Learning Engineer',
  'Data Scientist',
  'Data Analyst',
  'Cloud Engineer',
  'Full Stack Developer',
];

export default function TargetRoleModal({
  isOpen,
  onClose,
  onSaved,
  initialMode = 'select', // 'select' | 'custom'
}) {
  const { profile, refreshProfile } = useAuth();
  const [careers, setCareers] = useState([]);
  const [loadingCareers, setLoadingCareers] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [mode, setMode] = useState(initialMode); // 'predefined' | 'custom'
  const [selectedCareerId, setSelectedCareerId] = useState(null);
  const [customRoleInput, setCustomRoleInput] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!isOpen) return;
    setError('');
    setSearchQuery('');

    if (initialMode === 'custom' || profile?.is_custom_role) {
      setMode('custom');
      setCustomRoleInput(profile?.custom_target_role || '');
    } else {
      setMode('predefined');
      setSelectedCareerId(profile?.target_career_id || null);
      setCustomRoleInput('');
    }

    async function load() {
      try {
        setLoadingCareers(true);
        const data = await api.getCareers();
        setCareers(data.careers || []);
        if (!profile?.is_custom_role && !profile?.target_career_id && data.careers?.length) {
          setSelectedCareerId(data.careers[0].id);
        }
      } catch (err) {
        setError('Unable to load predefined career roles right now. You can still enter a custom role.');
      } finally {
        setLoadingCareers(false);
      }
    }
    load();
  }, [isOpen, initialMode, profile?.is_custom_role, profile?.target_career_id, profile?.custom_target_role]);

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e) => {
      if (e.key === 'Escape' && !saving) onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [isOpen, saving, onClose]);

  const filteredCareers = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    if (!q) return careers;
    return careers.filter(
      (c) =>
        c.title?.toLowerCase().includes(q) ||
        c.category?.toLowerCase().includes(q)
    );
  }, [careers, searchQuery]);

  if (!isOpen) return null;

  const handleSave = async (e) => {
    if (e) e.preventDefault();
    setError('');

    if (mode === 'custom') {
      const cleaned = customRoleInput.replace(/\s+/g, ' ').trim();
      if (!cleaned) {
        setError('Please enter your desired career role.');
        return;
      }
      if (cleaned.length < 2) {
        setError('Career role must be at least 2 characters long.');
        return;
      }
      if (cleaned.length > 100) {
        setError('Career role must be 100 characters or fewer.');
        return;
      }
      if (!/[A-Za-z]/.test(cleaned)) {
        setError('Please enter a valid career role containing letters.');
        return;
      }

      try {
        setSaving(true);
        const res = await api.saveCustomRole(cleaned);
        await refreshProfile();
        if (onSaved) onSaved(res);
        onClose();
      } catch (err) {
        setError(err.message || 'Failed to save custom role and generate recommendations. Please try again.');
      } finally {
        setSaving(false);
      }
    } else {
      if (!selectedCareerId) {
        setError('Please select a career role or switch to Custom Role.');
        return;
      }
      try {
        setSaving(true);
        const res = await api.selectCareerGoal(selectedCareerId);
        // Ensure gap analysis & roadmap are refreshed for the newly selected predefined role
        await Promise.all([
          api.getSkillGapAnalysis(selectedCareerId).catch(() => null),
          api.generateRoadmap({ career_id: selectedCareerId, force_regenerate: false }).catch(() => null),
        ]);
        await refreshProfile();
        if (onSaved) onSaved(res);
        onClose();
      } catch (err) {
        setError(err.message || 'Failed to update target role. Please try again.');
      } finally {
        setSaving(false);
      }
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-4 bg-slate-900/60 dark:bg-black/80 backdrop-blur-xs animate-in fade-in duration-150"
      onClick={() => !saving && onClose()}
      role="dialog"
      aria-modal="true"
      aria-labelledby="target-role-modal-title"
    >
      <div
        className="w-full max-w-2xl max-h-[90vh] bg-white dark:bg-neutral-950 rounded-3xl border border-slate-200 dark:border-neutral-800 shadow-2xl flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="px-5 sm:px-6 py-4 border-b border-slate-100 dark:border-neutral-800 flex items-center justify-between gap-4">
          <div className="flex items-center space-x-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-blue-600 to-indigo-600 text-white flex items-center justify-center shadow-md shadow-blue-500/20 shrink-0">
              <Compass size={20} />
            </div>
            <div>
              <h3 id="target-role-modal-title" className="text-base sm:text-lg font-extrabold text-slate-900 dark:text-white leading-tight">
                Switch Target Role
              </h3>
              <p className="text-xs text-slate-500 dark:text-neutral-400">
                Choose a predefined career path or enter any custom role for AI analysis.
              </p>
            </div>
          </div>

          <button
            type="button"
            onClick={onClose}
            disabled={saving}
            aria-label="Close modal"
            className="p-2 rounded-xl text-slate-400 hover:text-slate-700 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-neutral-900 transition-colors disabled:opacity-40 cursor-pointer"
          >
            <X size={18} />
          </button>
        </div>

        {/* Mode Switcher Tabs */}
        <div className="px-5 sm:px-6 pt-4 pb-2">
          <div className="grid grid-cols-2 gap-2 p-1 rounded-xl bg-slate-100 dark:bg-neutral-900 border border-slate-200/80 dark:border-neutral-800">
            <button
              type="button"
              disabled={saving}
              onClick={() => {
                setMode('predefined');
                setError('');
              }}
              className={`inline-flex items-center justify-center space-x-2 py-2 px-3 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                mode === 'predefined'
                  ? 'bg-white dark:bg-neutral-800 text-blue-700 dark:text-white shadow-xs'
                  : 'text-slate-600 dark:text-neutral-400 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              <Briefcase size={14} />
              <span>Predefined Roles</span>
            </button>

            <button
              type="button"
              disabled={saving}
              onClick={() => {
                setMode('custom');
                setError('');
              }}
              className={`inline-flex items-center justify-center space-x-2 py-2 px-3 rounded-lg text-xs font-bold transition-all cursor-pointer ${
                mode === 'custom'
                  ? 'bg-white dark:bg-neutral-800 text-purple-700 dark:text-white shadow-xs'
                  : 'text-slate-600 dark:text-neutral-400 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              <Sparkles size={14} />
              <span>Custom Role</span>
            </button>
          </div>
        </div>

        {/* Body */}
        <form onSubmit={handleSave} className="flex-1 overflow-y-auto px-5 sm:px-6 py-3 space-y-4">
          {error && (
            <div className="p-3 rounded-xl bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 text-xs font-medium flex items-start space-x-2">
              <AlertCircle size={15} className="shrink-0 mt-0.5" />
              <span>{error}</span>
            </div>
          )}

          {mode === 'predefined' ? (
            <div className="space-y-3">
              {/* Search predefined roles */}
              <div className="relative">
                <Search size={15} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search predefined career roles..."
                  className="w-full pl-10 pr-4 py-2.5 text-xs sm:text-sm rounded-xl bg-slate-50 dark:bg-neutral-900 border border-slate-300 dark:border-neutral-700 text-slate-900 dark:text-white focus:outline-hidden focus:ring-2 focus:ring-blue-500"
                />
              </div>

              {loadingCareers ? (
                <div className="py-10 text-center">
                  <Loader2 className="animate-spin text-blue-600 mx-auto" size={28} />
                  <p className="text-xs text-slate-500 mt-2">Loading career roles...</p>
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 max-h-64 overflow-y-auto pr-1">
                  {filteredCareers.map((career) => {
                    const isSelected = selectedCareerId === career.id;
                    const isCurrent = !profile?.is_custom_role && profile?.target_career_id === career.id;
                    return (
                      <button
                        key={career.id}
                        type="button"
                        onClick={() => setSelectedCareerId(career.id)}
                        className={`text-left p-3.5 rounded-xl border transition-all cursor-pointer flex items-start justify-between gap-2 ${
                          isSelected
                            ? 'bg-blue-50/80 dark:bg-neutral-800 border-blue-600 dark:border-white ring-1 ring-blue-500/30'
                            : 'bg-white dark:bg-neutral-900/60 border-slate-200 dark:border-neutral-800 hover:border-blue-300 dark:hover:border-neutral-600'
                        }`}
                      >
                        <div className="min-w-0">
                          <div className="text-xs sm:text-sm font-bold text-slate-900 dark:text-white truncate">
                            {career.title}
                          </div>
                          <div className="text-[11px] text-slate-500 dark:text-neutral-400 truncate mt-0.5">
                            {career.category}
                          </div>
                        </div>
                        {(isSelected || isCurrent) && (
                          <CheckCircle2
                            size={16}
                            className={`shrink-0 mt-0.5 ${isSelected ? 'text-blue-600 dark:text-white' : 'text-emerald-500'}`}
                          />
                        )}
                      </button>
                    );
                  })}

                  {/* Quick shortcut card to Custom Role */}
                  <button
                    type="button"
                    onClick={() => {
                      setMode('custom');
                      if (searchQuery.trim()) setCustomRoleInput(searchQuery.trim());
                    }}
                    className="text-left p-3.5 rounded-xl border border-dashed border-purple-400 dark:border-neutral-600 bg-purple-50/50 dark:bg-neutral-900 hover:bg-purple-50 dark:hover:bg-neutral-800 transition-all cursor-pointer flex items-center space-x-2.5"
                  >
                    <Sparkles size={16} className="text-purple-600 dark:text-neutral-200 shrink-0" />
                    <div className="min-w-0">
                      <div className="text-xs sm:text-sm font-bold text-purple-800 dark:text-white">
                        Custom Role
                      </div>
                      <div className="text-[11px] text-purple-600 dark:text-neutral-400 truncate">
                        {searchQuery.trim()
                          ? `Use "${searchQuery.trim()}"`
                          : 'Enter any career role you want'}
                      </div>
                    </div>
                  </button>
                </div>
              )}

              {filteredCareers.length === 0 && !loadingCareers && (
                <p className="text-xs text-slate-500 dark:text-neutral-400 text-center py-2">
                  No predefined role matched "{searchQuery}". Click the <strong>Custom Role</strong> card above to use it!
                </p>
              )}
            </div>
          ) : (
            <div className="space-y-4">
              <div className="space-y-1.5">
                <label
                  htmlFor="custom-role-input"
                  className="block text-xs font-bold uppercase tracking-wider text-slate-700 dark:text-neutral-300"
                >
                  Custom Career Role
                </label>
                <input
                  id="custom-role-input"
                  type="text"
                  value={customRoleInput}
                  onChange={(e) => {
                    setCustomRoleInput(e.target.value);
                    if (error) setError('');
                  }}
                  maxLength={100}
                  disabled={saving}
                  autoFocus
                  placeholder="Enter your desired career role"
                  className="w-full px-4 py-3 text-sm rounded-xl bg-slate-50 dark:bg-neutral-900 border border-slate-300 dark:border-neutral-700 text-slate-900 dark:text-white placeholder-slate-400 dark:placeholder-neutral-500 focus:outline-hidden focus:ring-2 focus:ring-blue-500"
                />
                <div className="flex items-center justify-between text-[11px] text-slate-400">
                  <span>AI will generate required technical skills, soft skills, roadmap, resources & projects.</span>
                  <span>{customRoleInput.length}/100</span>
                </div>
              </div>

              <div className="space-y-2">
                <span className="text-[11px] font-bold uppercase tracking-wider text-slate-500 dark:text-neutral-400">
                  Popular Examples
                </span>
                <div className="flex flex-wrap gap-2">
                  {EXAMPLE_CUSTOM_ROLES.map((role) => (
                    <button
                      key={role}
                      type="button"
                      disabled={saving}
                      onClick={() => {
                        setCustomRoleInput(role);
                        setError('');
                      }}
                      className={`px-3 py-1.5 rounded-lg text-xs font-semibold border transition-colors cursor-pointer ${
                        customRoleInput.toLowerCase() === role.toLowerCase()
                          ? 'bg-blue-600 dark:bg-white text-white dark:text-black border-blue-600 dark:border-white'
                          : 'bg-slate-50 dark:bg-neutral-900 text-slate-700 dark:text-neutral-300 border-slate-200 dark:border-neutral-700 hover:border-blue-400 dark:hover:border-neutral-500'
                      }`}
                    >
                      {role}
                    </button>
                  ))}
                </div>
              </div>

              {saving && (
                <div className="p-4 rounded-xl bg-blue-50 dark:bg-neutral-900 border border-blue-200 dark:border-neutral-700 flex items-center space-x-3 text-xs text-blue-800 dark:text-neutral-200">
                  <Loader2 size={18} className="animate-spin text-blue-600 dark:text-white shrink-0" />
                  <div>
                    <p className="font-bold">Generating AI Career Profile & Roadmap...</p>
                    <p className="text-[11px] text-blue-700/80 dark:text-neutral-400">
                      Building skill benchmarks, gap analysis, learning resources, and projects for "{customRoleInput.trim()}".
                    </p>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* Footer Buttons */}
          <div className="pt-4 mt-2 border-t border-slate-100 dark:border-neutral-800 flex items-center justify-end space-x-2.5">
            <button
              type="button"
              onClick={onClose}
              disabled={saving}
              className="px-4 py-2.5 rounded-xl border border-slate-300 dark:border-neutral-700 text-slate-700 dark:text-neutral-300 hover:bg-slate-100 dark:hover:bg-neutral-900 text-xs font-bold transition-colors disabled:opacity-50 cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={saving}
              className="inline-flex items-center justify-center space-x-2 px-5 py-2.5 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 dark:from-white dark:to-neutral-200 dark:text-black text-white text-xs font-bold shadow-md shadow-blue-500/20 dark:shadow-none transition-all disabled:opacity-60 cursor-pointer"
            >
              {saving ? (
                <>
                  <Loader2 size={14} className="animate-spin" />
                  <span>{mode === 'custom' ? 'Generating...' : 'Saving...'}</span>
                </>
              ) : (
                <>
                  <CheckCircle2 size={14} />
                  <span>Save</span>
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
