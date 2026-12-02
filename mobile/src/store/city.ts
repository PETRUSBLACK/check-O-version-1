import { create } from "zustand";

/**
 * Which city the shopper is shopping in.
 *
 * `null` means "near me": shops around the phone's location, as before. A city
 * name (for example "Lagos") shows that city's shops from wherever the shopper
 * is standing. Kept in memory, so it resets to "near me" when the app is
 * reopened, which is the safe default.
 */
interface CityState {
  city: string | null;
  setCity: (city: string | null) => void;
}

export const useCity = create<CityState>((set) => ({
  city: null,
  setCity: (city) => set({ city }),
}));
