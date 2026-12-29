import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import {
  BookOpen,
  ExternalLink,
  Search,
  CheckCircle2,
  Clock,
  Sparkles,
  Loader2,
  RefreshCw,
  Layers,
  Code2,
  Terminal,
  Database,
  Cloud,
  Cpu,
  ArrowRight,
  Filter,
  X
} from 'lucide-react';
import { api } from '../../api/client';
import { useAuth } from '../../context/AuthContext';

export default function LearningResourcesPage() {
  const { profile } = useAuth();
  const [resources, setResources] = useState([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedType, setSelectedType] = useState('All');
  const [selectedDifficulty, setSelectedDifficulty] = useState('All');
  const [selectedSkillFilter, setSelectedSkillFilter] = useState('All');

  // AI live search state
  const [aiSearching, setAiSearching] = useState(false);
  const [aiResults, setAiResults] = useState([]);
  const [aiSearchActive, setAiSearchActive] = useState(false);
  const [aiSearchedQuery, setAiSearchedQuery] = useState('');

  // Initial load & refresh whenever student switches target role (predefined or custom)
  useEffect(() => {
    async function loadResources() {
      try {
        setLoading(true);
        const data = await api.recommendResources();
        setResources(data.resources || []);
      } catch (err) {
        console.error('Failed to load resources:', err);
      } finally {
        setLoading(false);
      }
    }
    loadResources();
  }, [profile?.target_career_id, profile?.custom_role_id, profile?.is_custom_role]);

  const resourceTypes = [
    'All',
    'Official Documentation',
    'Free Online Course',
    'Practice Platform',
  ];

  const difficulties = ['All', 'Beginner', 'Intermediate', 'Advanced'];

  const quickSkillPills = [
    'All',
    'Java',
    'Python',
    'Data Structures',
    'C++',
    'C',
    'React',
    'SQL',
    'Cloud Computing',
    'Machine Learning'
  ];

  // Perform AI-powered real-time resource search
  const handleAiSearch = async (queryToSearch) => {
    const q = (queryToSearch || searchQuery).trim();
    if (!q) return;

    setAiSearching(true);
    try {
      const data = await api.searchResources({
        skill: q,
        topic: selectedDifficulty !== 'All' ? selectedDifficulty : undefined
      });
      setAiResults(data.resources || []);
      setAiSearchedQuery(q);
      setAiSearchActive(true);
    } catch (err) {
      console.error('AI search failed:', err);
      alert(err.message || 'AI search failed. Please try again.');
    } finally {
      setAiSearching(false);
    }
  };

  const handleClearAiSearch = () => {
    setAiSearchActive(false);
    setAiResults([]);
    setAiSearchedQuery('');
  };

  // Smart multi-keyword filtering on catalog resources
  const filtered = resources.filter(res => {
    // 1. Difficulty match
    const matchesDiff = selectedDifficulty === 'All' || res.difficulty?.toLowerCase() === selectedDifficulty.toLowerCase();

    // 2. Resource type match
    const matchesType = selectedType === 'All' || res.resource_type === selectedType;

    // 3. Quick skill pill match
    const matchesSkillPill = selectedSkillFilter === 'All' || res.skill_name?.toLowerCase().includes(selectedSkillFilter.toLowerCase());

    // 4. Multi-word search query match
    if (!searchQuery.trim()) {
      return matchesDiff && matchesType && matchesSkillPill;
    }

    const words = searchQuery.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const corpus = `${res.title} ${res.skill_name} ${res.description} ${res.resource_type} ${res.difficulty} ${res.url}`.toLowerCase();

    // If query has multiple words (e.g. "java programming"), match if any primary keyword matches or all words match
    const matchesQuery = words.every(w => corpus.includes(w)) || words.some(w => corpus.includes(w));

    return matchesDiff && matchesType && matchesSkillPill && matchesQuery;
  });

  return (
    <div className="space-y-6 animate-in fade-in duration-300">
      {/* Top Banner / Header */}
      <div className="bg-white dark:bg-neutral-900 rounded-2xl p-6 border border-slate-200/90 dark:border-neutral-800 shadow-xs flex flex-col lg:flex-row lg:items-center justify-between gap-4 transition-colors">
        <div className="space-y-1">
          <div className="inline-flex items-center space-x-1.5 px-2.5 py-0.5 rounded-full bg-blue-50 dark:bg-neutral-800 text-blue-700 dark:text-neutral-200 text-xs font-bold border border-blue-200 dark:border-neutral-700">
            <BookOpen size={14} />
            <span>Curated Curriculum & AI Resource Engine</span>
          </div>
          <h2 className="text-xl sm:text-2xl font-extrabold text-slate-900 dark:text-white tracking-tight">
            Vetted Engineering Learning Resources
          </h2>
          <p className="text-xs sm:text-sm text-slate-500 dark:text-neutral-400 max-w-2xl leading-relaxed">
            Verified official documentation, free full-length university courses, and interactive coding platforms. Browse our curriculum or use AI to search any skill.
          </p>
        </div>

        <div className="flex flex-col sm:flex-row items-start sm:items-center gap-2.5 shrink-0">
          <Link
            to="/resources"
            className="inline-flex items-center space-x-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 dark:from-white dark:to-neutral-200 text-white dark:text-black font-bold text-xs shadow-md shadow-blue-500/20 dark:shadow-none transition-all"
          >
            <Sparkles size={14} />
            <span>Dedicated AI Finder</span>
            <ArrowRight size={13} />
          </Link>
          <div className="text-xs text-slate-600 dark:text-neutral-400 bg-slate-50 dark:bg-neutral-800/80 px-3 py-2 rounded-xl border border-slate-200 dark:border-neutral-700">
            <span className="font-bold text-slate-900 dark:text-white">{resources.length} Verified Resources</span> in Catalog
          </div>
        </div>
      </div>

      {/* AI Real-Time Search Bar Card */}
      <div className="bg-gradient-to-r from-blue-50/80 via-indigo-50/40 to-slate-50 dark:from-neutral-900 dark:via-neutral-900/60 dark:to-neutral-900 p-5 rounded-2xl border border-blue-200/80 dark:border-neutral-800 shadow-sm space-y-3">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center space-x-2">
            <div className="w-8 h-8 rounded-lg bg-blue-600 dark:bg-white text-white dark:text-black flex items-center justify-center font-bold shadow-xs">
              <Sparkles size={16} />
            </div>
            <div>
              <h4 className="text-sm font-bold text-slate-900 dark:text-white">
                AI Resource Finder
              </h4>
              <p className="text-[11px] text-slate-500 dark:text-neutral-400">
                Type any skill, framework, or topic to find verified tutorials
              </p>
            </div>
          </div>

          {aiSearchActive && (
            <button
              type="button"
              onClick={handleClearAiSearch}
              className="inline-flex items-center space-x-1 px-2.5 py-1 rounded-lg text-xs font-semibold bg-white dark:bg-neutral-800 text-slate-600 dark:text-neutral-300 border border-slate-200 dark:border-neutral-700 hover:bg-slate-100"
            >
              <X size={13} />
              <span>Clear AI Search ({aiResults.length} found)</span>
            </button>
          )}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleAiSearch(searchQuery);
          }}
          className="flex flex-col sm:flex-row gap-2.5"
        >
          <div className="relative flex-1">
            <Search size={16} className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-400" />
            <input
              type="text"
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              placeholder="Search or enter any skill: Java, Python, C++, React, DSA, Spring Boot..."
              className="w-full pl-10 pr-4 py-2.5 text-xs sm:text-sm rounded-xl bg-white dark:bg-neutral-950 border border-slate-300 dark:border-neutral-700 text-slate-900 dark:text-white placeholder-slate-400 focus:outline-hidden focus:ring-2 focus:ring-blue-500 shadow-xs"
            />
          </div>

          <button
            type="submit"
            disabled={aiSearching || !searchQuery.trim()}
            className="inline-flex items-center justify-center space-x-2 px-5 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 dark:bg-white dark:hover:bg-neutral-200 text-white dark:text-black font-bold text-xs shadow-md shadow-blue-500/20 dark:shadow-none transition-all cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed shrink-0"
          >
            {aiSearching ? (
              <>
                <RefreshCw size={14} className="animate-spin" />
                <span>Searching AI...</span>
              </>
            ) : (
              <>
                <Sparkles size={14} />
                <span>Search with AI</span>
              </>
            )}
          </button>
        </form>

        {/* Quick Skill Selector Pills */}
        <div className="flex items-center space-x-1.5 overflow-x-auto pb-1 pt-1">
          <span className="text-[11px] font-bold text-slate-500 dark:text-neutral-400 uppercase tracking-wider shrink-0 mr-1">
            Quick Skills:
          </span>
          {quickSkillPills.map(skill => (
            <button
              key={skill}
              type="button"
              onClick={() => {
                setSelectedSkillFilter(skill);
                if (skill !== 'All') {
                  setSearchQuery(skill);
                } else {
                  setSearchQuery('');
                  handleClearAiSearch();
                }
              }}
              className={`px-2.5 py-1 rounded-lg text-xs font-semibold shrink-0 transition-colors ${
                selectedSkillFilter === skill
                  ? 'bg-blue-600 dark:bg-white text-white dark:text-black shadow-xs'
                  : 'bg-white dark:bg-neutral-800 text-slate-700 dark:text-neutral-300 hover:bg-slate-100 dark:hover:bg-neutral-700 border border-slate-200 dark:border-neutral-700'
              }`}
            >
              {skill}
            </button>
          ))}
        </div>
      </div>

      {/* AI Live Search Results Section (If AI search was executed) */}
      {aiSearchActive && (
        <div className="space-y-4 p-5 rounded-2xl bg-white dark:bg-neutral-900 border border-blue-200 dark:border-neutral-800 shadow-sm animate-in fade-in">
          <div className="flex items-center justify-between pb-3 border-b border-slate-100 dark:border-neutral-800">
            <div className="flex items-center space-x-2">
              <Sparkles size={16} className="text-blue-600 dark:text-neutral-300" />
              <h3 className="text-base font-bold text-slate-900 dark:text-white">
                Live AI Curated Results for "{aiSearchedQuery}"
              </h3>
              <span className="text-xs px-2 py-0.5 rounded-full bg-blue-50 dark:bg-neutral-800 text-blue-700 dark:text-neutral-300 font-semibold">
                {aiResults.length} Resources Found
              </span>
            </div>
            <button
              type="button"
              onClick={handleClearAiSearch}
              className="text-xs text-slate-500 hover:text-slate-800 dark:hover:text-white"
            >
              Close AI Results
            </button>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {aiResults.map((item, idx) => (
              <div
                key={idx}
                className="p-5 rounded-xl bg-slate-50 dark:bg-neutral-950 border border-slate-200/80 dark:border-neutral-800 space-y-3 flex flex-col justify-between"
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-bold px-2.5 py-0.5 rounded-md bg-blue-100 dark:bg-neutral-800 text-blue-800 dark:text-neutral-200">
                      {item.platform || 'Verified Platform'}
                    </span>
                    <span className="text-[10px] font-bold px-2 py-0.5 rounded-md bg-slate-200 dark:bg-neutral-800 text-slate-700 dark:text-neutral-300">
                      {item.difficulty || 'Intermediate'}
                    </span>
                  </div>
                  <h4 className="font-bold text-slate-900 dark:text-white text-sm">
                    {item.title}
                  </h4>
                  <p className="text-xs text-slate-600 dark:text-neutral-400 leading-relaxed">
                    {item.description}
                  </p>
                  {item.what_you_will_learn && (
                    <div className="p-2.5 rounded-lg bg-white dark:bg-neutral-900 text-xs text-slate-600 dark:text-neutral-400 space-y-0.5">
                      <span className="font-bold text-slate-700 dark:text-neutral-300">What you will learn:</span>
                      <p>{item.what_you_will_learn}</p>
                    </div>
                  )}
                  {item.why_recommended && (
                    <p className="text-[11px] text-blue-800 dark:text-neutral-300 italic">
                      AI Note: "{item.why_recommended}"
                    </p>
                  )}
                </div>

                <a
                  href={item.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="w-full inline-flex items-center justify-center space-x-1.5 py-2 px-3 rounded-lg bg-slate-900 hover:bg-blue-600 dark:bg-white dark:text-black dark:hover:bg-neutral-200 text-white font-bold text-xs transition-colors"
                >
                  <span>Open Resource</span>
                  <ExternalLink size={13} />
                </a>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* Curriculum Catalog Filters */}
      <div className="bg-white dark:bg-neutral-900 p-4 rounded-2xl border border-slate-200/90 dark:border-neutral-800 shadow-xs flex flex-col md:flex-row items-center justify-between gap-4 transition-colors">
        {/* Type pills */}
        <div className="flex items-center space-x-1 w-full md:w-auto overflow-x-auto pb-1 md:pb-0">
          {resourceTypes.map(t => (
            <button
              key={t}
              onClick={() => setSelectedType(t)}
              className={`px-3 py-1.5 rounded-lg text-xs font-semibold shrink-0 transition-colors ${
                selectedType === t
                  ? 'bg-blue-600 dark:bg-white text-white dark:text-black shadow-xs'
                  : 'bg-slate-100 dark:bg-neutral-800 text-slate-600 dark:text-neutral-300 hover:bg-slate-200 dark:hover:bg-neutral-700'
              }`}
            >
              {t}
            </button>
          ))}
        </div>

        {/* Difficulty Filter */}
        <div className="flex items-center space-x-3 w-full md:w-auto">
          <select
            value={selectedDifficulty}
            onChange={(e) => setSelectedDifficulty(e.target.value)}
            className="w-full md:w-auto px-3.5 py-2 text-xs rounded-xl border border-slate-300 dark:border-neutral-700 bg-white dark:bg-neutral-950 font-semibold text-slate-700 dark:text-neutral-200 focus:outline-hidden focus:ring-2 focus:ring-blue-500"
          >
            {difficulties.map(d => (
              <option key={d} value={d}>Difficulty: {d}</option>
            ))}
          </select>

          {searchQuery && (
            <button
              type="button"
              onClick={() => {
                setSearchQuery('');
                setSelectedSkillFilter('All');
              }}
              className="px-2.5 py-2 rounded-xl text-xs font-bold text-slate-500 hover:text-slate-800 dark:hover:text-white shrink-0"
            >
              Reset
            </button>
          )}
        </div>
      </div>

      {/* Catalog Resources Grid */}
      {loading ? (
        <div className="py-20 text-center">
          <Loader2 className="animate-spin text-blue-600 mx-auto" size={36} />
          <p className="text-xs text-slate-500 mt-2">Loading verified learning resources...</p>
        </div>
      ) : filtered.length === 0 ? (
        <div className="py-16 px-6 text-center bg-white dark:bg-neutral-900 rounded-2xl border border-slate-200 dark:border-neutral-800 space-y-4">
          <BookOpen className="text-slate-300 dark:text-neutral-600 mx-auto" size={44} />
          <div className="space-y-1">
            <h4 className="text-base font-bold text-slate-800 dark:text-white">
              No catalog resources match "{searchQuery || selectedDifficulty}"
            </h4>
            <p className="text-xs text-slate-500 dark:text-neutral-400 max-w-md mx-auto">
              Our AI engine can instantly search and compile verified tutorials, courses, and documentation for this exact skill.
            </p>
          </div>

          <button
            type="button"
            onClick={() => handleAiSearch(searchQuery)}
            disabled={aiSearching || !searchQuery.trim()}
            className="inline-flex items-center space-x-2 px-5 py-2.5 rounded-xl bg-blue-600 hover:bg-blue-700 dark:bg-white dark:text-black font-bold text-xs text-white shadow-md transition-all cursor-pointer"
          >
            <Sparkles size={14} />
            <span>Search AI Engine for "{searchQuery || 'this skill'}"</span>
          </button>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-5">
          {filtered.map((res) => (
            <div
              key={res.id}
              className="p-5 rounded-2xl bg-white dark:bg-neutral-900 border border-slate-200/90 dark:border-neutral-800 shadow-xs hover:shadow-md transition-all flex flex-col justify-between space-y-4 group"
            >
              <div className="space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="px-2.5 py-0.5 rounded-md bg-blue-50 dark:bg-neutral-800 text-blue-700 dark:text-neutral-200 text-[10px] font-bold uppercase tracking-wider">
                    {res.skill_name || 'Engineering Skill'}
                  </span>
                  <div className="flex items-center space-x-1.5">
                    {res.is_gap_skill && (
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded-md bg-emerald-100 dark:bg-emerald-950/60 text-emerald-800 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800">
                        Career Gap
                      </span>
                    )}
                    <span className={`text-[10px] font-bold px-2 py-0.5 rounded-md ${
                      res.difficulty === 'Beginner' ? 'bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800' :
                      res.difficulty === 'Intermediate' ? 'bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-300 border border-amber-200 dark:border-amber-800' :
                      'bg-purple-50 dark:bg-purple-950/40 text-purple-700 dark:text-purple-300 border border-purple-200 dark:border-purple-800'
                    }`}>
                      {res.difficulty}
                    </span>
                  </div>
                </div>

                <div>
                  <h3 className="font-bold text-slate-900 dark:text-white text-sm leading-snug group-hover:text-blue-600 dark:group-hover:text-neutral-300 transition-colors">
                    {res.title}
                  </h3>
                  <p className="text-xs text-slate-600 dark:text-neutral-400 line-clamp-3 mt-1.5 leading-relaxed">
                    {res.description}
                  </p>
                </div>
              </div>

              <div className="pt-3 border-t border-slate-100 dark:border-neutral-800 space-y-3">
                <div className="flex items-center justify-between text-[11px] text-slate-500 dark:text-neutral-400 font-medium">
                  <span className="flex items-center space-x-1">
                    <Clock size={12} />
                    <span>{res.estimated_duration || 'Self-paced'}</span>
                  </span>
                  <span className="truncate max-w-[130px] font-semibold">{res.resource_type}</span>
                </div>

                <a
                  href={res.url}
                  target="_blank"
                  rel="noreferrer"
                  className="w-full inline-flex items-center justify-center space-x-1.5 py-2 px-3 rounded-xl bg-slate-50 hover:bg-blue-600 hover:text-white dark:bg-neutral-800 dark:hover:bg-neutral-700 dark:text-neutral-200 text-blue-700 font-bold text-xs border border-slate-200/80 dark:border-neutral-700 transition-all group"
                >
                  <span>Open Resource</span>
                  <ExternalLink size={13} className="group-hover:translate-x-0.5 transition-transform" />
                </a>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
