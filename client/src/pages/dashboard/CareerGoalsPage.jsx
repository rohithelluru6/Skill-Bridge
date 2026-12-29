import React, { useState, useEffect } from 'react';
import {
  Compass,
  CheckCircle2,
  Brain,
  Code2,
  LineChart,
  Layers,
  Cloud,
  Terminal,
  ShieldCheck,
  BarChart3,
  Palette,
  ArrowRight,
  Loader2,
  Star,
  ExternalLink,
  ChevronRight,
  Sparkles,
  RefreshCw,
  Wrench,
  BookOpen
} from 'lucide-react';
import { api } from '../../api/client';
import { useAuth } from '../../context/AuthContext';
import TargetRoleModal from '../../components/common/TargetRoleModal';
import confetti from 'canvas-confetti';

const ICON_MAP = {
  Brain,
  Code2,
  LineChart,
  Layers,
  Cloud,
  Terminal,
  ShieldCheck,
  BarChart3,
  Palette,
  Briefcase: Compass,
};

export default function CareerGoalsPage() {
  const { profile, refreshProfile } = useAuth();
  const [careers, setCareers] = useState([]);
  const [selectedCareerId, setSelectedCareerId] = useState(profile?.target_career_id || null);
  const [showingCustom, setShowingCustom] = useState(Boolean(profile?.is_custom_role));
  const [activeCareerDetails, setActiveCareerDetails] = useState(null);
  const [loading, setLoading] = useState(true);
  const [detailsLoading, setDetailsLoading] = useState(false);
  const [savingGoal, setSavingGoal] = useState(false);
  const [regeneratingCustom, setRegeneratingCustom] = useState(false);
  const [notification, setNotification] = useState(null);
  const [roleModalOpen, setRoleModalOpen] = useState(false);

  useEffect(() => {
    async function loadCareers() {
      try {
        setLoading(true);
        const data = await api.getCareers();
        setCareers(data.careers || []);

        if (profile?.is_custom_role && profile?.custom_role_id) {
          setShowingCustom(true);
          setSelectedCareerId(null);
          await loadCustomDetails();
        } else {
          setShowingCustom(false);
          const initialId = profile?.target_career_id || (data.careers?.[0]?.id ?? 1);
          setSelectedCareerId(initialId);
          await loadDetails(initialId);
        }
      } catch (err) {
        console.error('Error fetching careers:', err);
      } finally {
        setLoading(false);
      }
    }
    loadCareers();
  }, [profile?.target_career_id, profile?.custom_role_id, profile?.is_custom_role]);

  const loadCustomDetails = async () => {
    try {
      setDetailsLoading(true);
      const data = await api.getCurrentCustomRole();
      setActiveCareerDetails(data?.career ? data : null);
    } catch (err) {
      console.error('Error loading custom role details:', err);
    } finally {
      setDetailsLoading(false);
    }
  };

  const loadDetails = async (id) => {
    try {
      setDetailsLoading(true);
      const data = await api.getCareerDetails(id);
      setActiveCareerDetails(data);
    } catch (err) {
      console.error('Error loading career details:', err);
    } finally {
      setDetailsLoading(false);
    }
  };

  const handleSelectCard = (id) => {
    setShowingCustom(false);
    setSelectedCareerId(id);
    loadDetails(id);
  };

  const handleRegenerateCustom = async () => {
    const title = activeCareerDetails?.career?.title || profile?.custom_target_role;
    if (!title) return;
    try {
      setRegeneratingCustom(true);
      const res = await api.saveCustomRole(title, true);
      await refreshProfile();
      await loadCustomDetails();
      setNotification(`Regenerated AI blueprint for "${res.target_career_title}"!`);
      setTimeout(() => setNotification(null), 4000);
    } catch (err) {
      alert(err.message || 'Failed to regenerate custom role.');
    } finally {
      setRegeneratingCustom(false);
    }
  };

  const handleSetTarget = async (id) => {
    try {
      setSavingGoal(true);
      const res = await api.selectCareerGoal(id);
      await refreshProfile();
      confetti({
        particleCount: 70,
        spread: 60,
        origin: { y: 0.7 }
      });
      setNotification(`Target career updated to "${res.target_career_title}"!`);
      setTimeout(() => setNotification(null), 4000);
    } catch (err) {
      alert(err.message || 'Failed to update target career.');
    } finally {
      setSavingGoal(false);
    }
  };

  return (
    <div className="space-y-8">
      <TargetRoleModal
        isOpen={roleModalOpen}
        onClose={() => setRoleModalOpen(false)}
        initialMode="custom"
        onSaved={(res) => {
          confetti({ particleCount: 70, spread: 60, origin: { y: 0.7 } });
          setNotification(`Target career updated to "${res.target_career_title}"!`);
          setTimeout(() => setNotification(null), 5000);
        }}
      />

      {/* Header */}
      <div className="bg-white rounded-2xl p-6 border border-slate-200/90 shadow-xs flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="space-y-1">
          <div className="inline-flex items-center space-x-1.5 px-2.5 py-0.5 rounded-full bg-purple-50 text-purple-700 text-xs font-semibold">
            <Compass size={14} />
            <span>Career Exploration Hub</span>
          </div>
          <h2 className="text-xl font-extrabold text-slate-900 tracking-tight">
            Target Career Goals & Industry Standards
          </h2>
          <p className="text-xs sm:text-sm text-slate-500 max-w-xl">
            Choose a predefined engineering role or enter any custom career role to dynamically generate your AI skill gap analysis and roadmap.
          </p>
        </div>

        <div className="flex flex-col sm:flex-row items-start sm:items-center gap-3">
          <button
            type="button"
            onClick={() => setRoleModalOpen(true)}
            className="inline-flex items-center space-x-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 text-white text-xs font-bold shadow-md shadow-blue-500/20 cursor-pointer shrink-0"
          >
            <Sparkles size={14} />
            <span>{profile?.is_custom_role ? 'Change Custom Role' : 'Enter Custom Role'}</span>
          </button>
          {notification && (
            <div className="p-3 bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-bold rounded-xl flex items-center space-x-2 animate-in fade-in">
              <CheckCircle2 size={16} />
              <span>{notification}</span>
            </div>
          )}
        </div>
      </div>

      {/* Career Cards Carousel / Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {/* Custom Role Card */}
        <div
          onClick={() => {
            if (profile?.is_custom_role && profile?.custom_role_id) {
              setShowingCustom(true);
              setSelectedCareerId(null);
              loadCustomDetails();
            } else {
              setRoleModalOpen(true);
            }
          }}
          className={`p-5 rounded-2xl border-2 border-dashed transition-all cursor-pointer flex flex-col justify-between space-y-4 ${
            showingCustom && profile?.is_custom_role
              ? 'bg-gradient-to-br from-purple-50/80 to-blue-50/60 border-purple-600 shadow-md ring-2 ring-purple-500/20'
              : 'bg-white border-purple-300 hover:border-purple-500 hover:shadow-xs'
          }`}
        >
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <div className="w-10 h-10 rounded-xl bg-gradient-to-tr from-purple-600 to-indigo-600 text-white flex items-center justify-center shadow-xs">
                <Sparkles size={20} />
              </div>
              {profile?.is_custom_role ? (
                <span className="inline-flex items-center space-x-1 px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[11px] font-bold border border-emerald-200">
                  <CheckCircle2 size={12} />
                  <span>Active Custom Goal</span>
                </span>
              ) : (
                <span className="text-[10px] font-bold uppercase tracking-wider text-purple-600">
                  Any Role
                </span>
              )}
            </div>

            <div>
              <h3 className="font-bold text-slate-900 text-base">
                {profile?.is_custom_role ? profile.custom_target_role : 'Custom Role'}
              </h3>
              <p className="text-xs text-slate-600 line-clamp-2 mt-1">
                {profile?.is_custom_role
                  ? 'Your AI-configured custom career target with tailored skills, roadmap, resources, and projects.'
                  : 'Enter any career role such as AI Architect, Robotics Engineer, or anything else you aspire to become.'}
              </p>
            </div>
          </div>

          <div className="pt-3 border-t border-slate-100/80 flex items-center justify-between text-xs text-purple-700 font-semibold">
            <span>{profile?.is_custom_role ? 'Click to view details' : 'AI-Powered Generation'}</span>
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                setRoleModalOpen(true);
              }}
              className="inline-flex items-center space-x-0.5 hover:underline cursor-pointer"
            >
              <span>{profile?.is_custom_role ? 'Edit' : 'Create'}</span>
              <ChevronRight size={13} />
            </button>
          </div>
        </div>

        {careers.map((career) => {
          const Icon = ICON_MAP[career.icon_name] || Compass;
          const isSelected = !showingCustom && selectedCareerId === career.id;
          const isCurrentTarget = !profile?.is_custom_role && profile?.target_career_id === career.id;

          return (
            <div
              key={career.id}
              onClick={() => handleSelectCard(career.id)}
              className={`p-5 rounded-2xl border transition-all cursor-pointer flex flex-col justify-between space-y-4 ${
                isSelected
                  ? 'bg-gradient-to-br from-blue-50/70 to-indigo-50/40 border-blue-600 shadow-md ring-2 ring-blue-600/20'
                  : 'bg-white border-slate-200/90 hover:border-slate-300 hover:shadow-xs'
              }`}
            >
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <div className={`w-10 h-10 rounded-xl flex items-center justify-center ${
                    isSelected ? 'bg-blue-600 text-white' : 'bg-blue-50 text-blue-600'
                  }`}>
                    <Icon size={20} />
                  </div>
                  {isCurrentTarget ? (
                    <span className="inline-flex items-center space-x-1 px-2.5 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[11px] font-bold border border-emerald-200">
                      <CheckCircle2 size={12} />
                      <span>Active Goal</span>
                    </span>
                  ) : (
                    <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                      {career.category}
                    </span>
                  )}
                </div>

                <div>
                  <h3 className="font-bold text-slate-900 text-base">{career.title}</h3>
                  <p className="text-xs text-slate-600 line-clamp-2 mt-1">
                    {career.description}
                  </p>
                </div>
              </div>

              <div className="pt-3 border-t border-slate-100/80 flex items-center justify-between text-xs text-slate-500">
                <span>{career.average_salary_range}</span>
                <span className="font-semibold text-blue-600 flex items-center space-x-0.5">
                  <span>View Details</span>
                  <ChevronRight size={13} />
                </span>
              </div>
            </div>
          );
        })}
      </div>

      {/* Selected Career Detailed View */}
      {detailsLoading ? (
        <div className="py-16 text-center">
          <Loader2 className="animate-spin text-blue-600 mx-auto" size={32} />
          <p className="text-xs text-slate-500 mt-2">Loading detailed industry specs...</p>
        </div>
      ) : activeCareerDetails ? (
        <div className="bg-white rounded-3xl p-6 sm:p-8 border border-slate-200/90 shadow-xs space-y-8 animate-in fade-in duration-200">
          {/* Top banner of details */}
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 pb-6 border-b border-slate-100">
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="px-2.5 py-0.5 rounded-md bg-blue-100 text-blue-800 text-xs font-bold">
                  {activeCareerDetails.career.category}
                </span>
                <span className="px-2.5 py-0.5 rounded-md bg-emerald-100 text-emerald-800 text-xs font-bold">
                  Demand: {activeCareerDetails.career.demand_level}
                </span>
                {activeCareerDetails.career.is_custom_role && (
                  <span className="px-2.5 py-0.5 rounded-md bg-purple-100 text-purple-800 text-xs font-bold">
                    {activeCareerDetails.career.ai_provider || 'Custom Role'}
                  </span>
                )}
              </div>
              <h2 className="text-2xl font-black text-slate-900 tracking-tight">
                {activeCareerDetails.career.title}
              </h2>
              <p className="text-sm text-slate-600 max-w-2xl leading-relaxed">
                {activeCareerDetails.career.description}
              </p>
            </div>

            <div className="flex flex-col sm:flex-row items-center gap-3">
              {activeCareerDetails.career.is_custom_role ? (
                <>
                  <button
                    type="button"
                    onClick={handleRegenerateCustom}
                    disabled={regeneratingCustom}
                    className="w-full sm:w-auto inline-flex items-center justify-center space-x-2 px-5 py-3 rounded-xl border border-slate-300 text-slate-700 hover:bg-slate-50 font-bold text-xs cursor-pointer disabled:opacity-50"
                  >
                    <RefreshCw size={15} className={regeneratingCustom ? 'animate-spin' : ''} />
                    <span>{regeneratingCustom ? 'Regenerating...' : 'Regenerate AI Blueprint'}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setRoleModalOpen(true)}
                    className="w-full sm:w-auto inline-flex items-center justify-center space-x-2 px-5 py-3 rounded-xl bg-emerald-600 text-white font-bold text-xs shadow-md cursor-pointer"
                  >
                    <CheckCircle2 size={16} />
                    <span>Active Custom Role (Edit)</span>
                  </button>
                </>
              ) : (
                <button
                  onClick={() => handleSetTarget(activeCareerDetails.career.id)}
                  disabled={savingGoal || (!profile?.is_custom_role && profile?.target_career_id === activeCareerDetails.career.id)}
                  className={`w-full sm:w-auto inline-flex items-center justify-center space-x-2 px-6 py-3 rounded-xl font-bold text-xs transition-all shadow-md ${
                    !profile?.is_custom_role && profile?.target_career_id === activeCareerDetails.career.id
                      ? 'bg-emerald-600 text-white cursor-default'
                      : 'bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 text-white shadow-blue-500/25 cursor-pointer'
                  }`}
                >
                  {savingGoal ? (
                    <Loader2 size={16} className="animate-spin" />
                  ) : !profile?.is_custom_role && profile?.target_career_id === activeCareerDetails.career.id ? (
                    <>
                      <CheckCircle2 size={16} />
                      <span>Current Active Target Role</span>
                    </>
                  ) : (
                    <>
                      <Sparkles size={16} />
                      <span>Set As My Target Role</span>
                    </>
                  )}
                </button>
              )}
            </div>
          </div>

          {/* Industry Expectations Callout */}
          <div className="p-5 rounded-2xl bg-gradient-to-r from-slate-50 to-blue-50/40 border border-slate-200 space-y-1.5">
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-700">
              Industry Hiring Expectations
            </h4>
            <p className="text-xs sm:text-sm text-slate-600 leading-relaxed">
              {activeCareerDetails.career.industry_expectations}
            </p>
          </div>

          {/* Required Skills Grid */}
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-bold text-slate-900 uppercase tracking-wide">
                Required Technical & Professional Competencies
              </h4>
              <span className="text-xs text-slate-500">Benchmark Rating (0 - 5.0)</span>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
              {activeCareerDetails.required_skills?.map((req, idx) => (
                <div key={idx} className="p-4 rounded-xl border border-slate-200/80 bg-slate-50/50 space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-bold text-slate-800">{req.name}</span>
                    <span className="font-bold text-blue-600">{req.required_level} / 5.0</span>
                  </div>
                  <div className="w-full bg-slate-200 h-2 rounded-full overflow-hidden">
                    <div
                      className="bg-blue-600 h-full rounded-full"
                      style={{ width: `${(req.required_level / 5.0) * 100}%` }}
                    />
                  </div>
                  <div className="flex items-center justify-between text-[10px] text-slate-400">
                    <span>{req.category}</span>
                    <span className="font-semibold text-slate-600">{req.importance}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Tools & Technologies (Shown for custom roles when provided) */}
          {activeCareerDetails.tools_and_technologies?.length > 0 && (
            <div className="space-y-3 pt-2">
              <div className="flex items-center space-x-2">
                <Wrench size={15} className="text-indigo-600" />
                <h4 className="text-sm font-bold text-slate-900 uppercase tracking-wide">
                  Key Tools & Technologies
                </h4>
              </div>
              <div className="flex flex-wrap gap-2">
                {activeCareerDetails.tools_and_technologies.map((tool, i) => (
                  <span
                    key={i}
                    className="px-3 py-1 rounded-lg bg-indigo-50 text-indigo-800 border border-indigo-200 text-xs font-semibold"
                  >
                    {tool}
                  </span>
                ))}
              </div>
            </div>
          )}

          {/* Tiered Project Recommendations for this Career */}
          <div className="space-y-4 pt-4 border-t border-slate-100">
            <h4 className="text-sm font-bold text-slate-900 uppercase tracking-wide">
              Portfolio Project Blueprints for {activeCareerDetails.career.title}
            </h4>
            <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
              {activeCareerDetails.projects?.map((proj) => (
                <div key={proj.id} className="p-5 rounded-2xl border border-slate-200 bg-white space-y-3 flex flex-col justify-between">
                  <div className="space-y-2">
                    <span className={`text-[10px] uppercase font-bold px-2 py-0.5 rounded-md ${
                      proj.difficulty === 'Beginner' ? 'bg-emerald-100 text-emerald-800' :
                      proj.difficulty === 'Intermediate' ? 'bg-blue-100 text-blue-800' :
                      'bg-purple-100 text-purple-800'
                    }`}>
                      {proj.difficulty} Level
                    </span>
                    <h5 className="font-bold text-slate-900 text-sm">{proj.title}</h5>
                    <p className="text-xs text-slate-600 leading-relaxed">{proj.description}</p>
                  </div>

                  <div className="space-y-2 pt-2 border-t border-slate-100 text-xs">
                    <div className="flex flex-wrap gap-1">
                      {proj.technologies_required?.map((t, i) => (
                        <span key={i} className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-medium">
                          {t}
                        </span>
                      ))}
                    </div>
                    {proj.github_starter_url && (
                      <a
                        href={proj.github_starter_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center space-x-1 text-xs font-semibold text-blue-600 hover:underline pt-1"
                      >
                        <span>Starter Architecture</span>
                        <ExternalLink size={12} />
                      </a>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>

          {/* Learning Resources for this Career */}
          {activeCareerDetails.resources?.length > 0 && (
            <div className="space-y-4 pt-4 border-t border-slate-100">
              <div className="flex items-center space-x-2">
                <BookOpen size={15} className="text-blue-600" />
                <h4 className="text-sm font-bold text-slate-900 uppercase tracking-wide">
                  Recommended Learning Resources for {activeCareerDetails.career.title}
                </h4>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {activeCareerDetails.resources.slice(0, 6).map((res, idx) => (
                  <a
                    key={res.id || idx}
                    href={res.url}
                    target="_blank"
                    rel="noreferrer"
                    className="p-4 rounded-xl border border-slate-200 bg-slate-50/50 hover:border-blue-400 hover:bg-white transition-all flex flex-col justify-between space-y-2"
                  >
                    <div className="space-y-1">
                      <div className="flex items-center justify-between text-[10px] font-bold uppercase text-slate-400">
                        <span>{res.skill_name || res.platform}</span>
                        <span className="text-blue-600">{res.difficulty}</span>
                      </div>
                      <h5 className="font-bold text-slate-900 text-xs leading-snug">{res.title}</h5>
                      <p className="text-[11px] text-slate-600 line-clamp-2">{res.description}</p>
                    </div>
                    <div className="inline-flex items-center space-x-1 text-[11px] font-bold text-blue-600 pt-1">
                      <span>Open Resource</span>
                      <ExternalLink size={11} />
                    </div>
                  </a>
                ))}
              </div>
            </div>
          )}
        </div>
      ) : null}
    </div>
  );
}
