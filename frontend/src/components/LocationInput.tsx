import { useEffect, useId, useRef, useState } from 'react';
import { MapPin } from 'lucide-react';
import { fetchSuggestions } from '../api';
import type { PlaceSuggestion } from '../types';

interface LocationInputProps {
  id: string;
  name: string;
  label: string;
  value: string;
  placeholder: string;
  onChange: (value: string) => void;
}

export function LocationInput({
  id,
  name,
  label,
  value,
  placeholder,
  onChange,
}: LocationInputProps) {
  const listId = useId();
  const [suggestions, setSuggestions] = useState<PlaceSuggestion[]>([]);
  const [open, setOpen] = useState(false);
  const [isFocused, setIsFocused] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const containerRef = useRef<HTMLDivElement>(null);
  const skipFetchRef = useRef(true);

  useEffect(() => {
    if (skipFetchRef.current || !isFocused) {
      skipFetchRef.current = false;
      return;
    }
    const trimmed = value.trim();
    if (trimmed.length < 2) {
      setSuggestions([]);
      setOpen(false);
      return;
    }

    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      const items = await fetchSuggestions(trimmed, controller.signal).catch(() => []);
      setSuggestions(items);
      setActiveIndex(-1);
      setOpen(items.length > 0);
    }, 240);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [value, isFocused]);

  useEffect(() => {
    function handleOutside(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener('mousedown', handleOutside);
    return () => document.removeEventListener('mousedown', handleOutside);
  }, []);

  function selectSuggestion(item: PlaceSuggestion) {
    skipFetchRef.current = true;
    onChange(item.label);
    setOpen(false);
    setSuggestions([]);
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (!open || suggestions.length === 0) return;
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setActiveIndex((prev) => (prev + 1) % suggestions.length);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setActiveIndex((prev) => (prev <= 0 ? suggestions.length - 1 : prev - 1));
    } else if (e.key === 'Enter' && activeIndex >= 0) {
      e.preventDefault();
      selectSuggestion(suggestions[activeIndex]);
    } else if (e.key === 'Escape') {
      setOpen(false);
    }
  }

  return (
    <div className="field location-field" ref={containerRef}>
      <label htmlFor={id}>
        {label} <span aria-hidden="true" className="req-star">*</span>
      </label>
      <div className="input-with-icon">
        <MapPin size={16} className="input-icon" aria-hidden="true" />
        <input
          id={id}
          name={name}
          type="text"
          value={value}
          placeholder={placeholder}
          required
          autoComplete="off"
          autoCorrect="off"
          spellCheck={false}
          role="combobox"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          onChange={(e) => {
            skipFetchRef.current = false;
            onChange(e.target.value);
          }}
          onFocus={() => {
            setIsFocused(true);
            if (suggestions.length > 0) setOpen(true);
          }}
          onBlur={() => {
            setIsFocused(false);
            window.setTimeout(() => setOpen(false), 150);
          }}
          onKeyDown={handleKeyDown}
        />
      </div>
      {open && suggestions.length > 0 && (
        <ul id={listId} role="listbox" className="suggestions-list">
          {suggestions.map((item, idx) => (
            <li
              key={`${item.lat}-${item.lon}-${idx}`}
              role="option"
              aria-selected={idx === activeIndex}
              className={idx === activeIndex ? 'suggestion-item active' : 'suggestion-item'}
              onMouseDown={(e) => {
                e.preventDefault();
                selectSuggestion(item);
              }}
            >
              {item.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
