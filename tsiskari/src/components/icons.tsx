import type { SVGProps } from "react";

/** Единый набор контурных иконок: толщина 1.5, сетка 24. */
const make = (d: string) =>
  function Icon(p: SVGProps<SVGSVGElement>) {
    return (
      <svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...p}>
        <path d={d} />
      </svg>
    );
  };
export const IconBag = make("M5 8h14l1 12.5H4L5 8Zm3.5 2.5V7a3.5 3.5 0 0 1 7 0v3.5");
export const IconMenu = make("M3 8h18M3 16h18");
export const IconClose = make("m5 5 14 14M19 5 5 19");
export const IconPlus = make("M12 5v14M5 12h14");
export const IconMinus = make("M5 12h14");
export const IconSearch = make("M10.5 17a6.5 6.5 0 1 0 0-13 6.5 6.5 0 0 0 0 13Zm4.7-1.8L20.5 20.5");
export const IconArrow = make("M4 12h16m-6-6 6 6-6 6");
export const IconLeft = make("m15 5-7 7 7 7");
export const IconRight = make("m9 5 7 7-7 7");
export const IconCheck = make("m4.5 12.5 5 5 10-11");
export const IconBook = make("M4 5.5C7 4 10 4.5 12 6v14c-2-1.5-5-2-8-.5v-14Zm16 0C17 4 14 4.5 12 6v14c2-1.5 5-2 8-.5v-14Z");
export const IconCalendar = make("M4 6h16v14H4V6Zm0 4.5h16M8 3.5V8m8-4.5V8");
export const IconPin = make("M12 21c4.5-4.5 7-8 7-11a7 7 0 1 0-14 0c0 3 2.5 6.5 7 11Zm0-8.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Z");
export const IconChart = make("M4 20V4m0 16h16M8.5 16v-4m4 4V8m4 8v-6");
export const IconGear = make("M4 7h9m4 0h3M4 17h3m4 0h9M15 9.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Zm-6 10a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5Z");
export const IconImage = make("M4 5h16v14H4V5Zm0 11 5-5 4 4 2.5-2.5L20 17M15.5 9.5h.01");
export const IconTag = make("M4 4h8l8 8-8 8-8-8V4Zm4.5 4.5h.01");
export const IconOut = make("M14 4h5v16h-5M4 12h11m-4-4 4 4-4 4");
