/**
 * The app's icons: lucide (shadcn/ui's icon set, also used by the design template) drawn with the
 * template's 1.8 stroke. Kept under the names the pages already use.
 */
import {
  Activity, ArrowRight, Eye, EyeOff, Link2, Pencil, Play, SquareArrowOutUpRight, Trash2, UserCheck, UserCog, UserX, Wrench, KeyRound, ChevronRight, Bell, HeartPulse, Languages, LockKeyhole, ShieldCheck, Building2, CalendarCheck, ChartColumn, Check, Clock, FileText, Globe, House, Info,
  ListOrdered, LogOut, MapPin, Monitor, Phone, Plus, Printer, Search, Settings, Star, Stethoscope,
  TriangleAlert, User, Users, X, type LucideIcon, type LucideProps,
} from "lucide-react";

function icon(Icon: LucideIcon) {
  const Wrapped = (props: LucideProps) => <Icon strokeWidth={1.8} aria-hidden="true" {...props} />;
  Wrapped.displayName = Icon.displayName;
  return Wrapped;
}

export const SearchIcon = icon(Search);
export const CalendarIcon = icon(CalendarCheck);
export const QueueIcon = icon(ListOrdered);
export const BellIcon = icon(Bell);
export const ReportIcon = icon(FileText);
export const StarIcon = icon(Star);
export const CheckIcon = icon(Check);
export const ArrowIcon = icon(ArrowRight);
export const GlobeIcon = icon(Globe);
export const UserIcon = icon(User);
export const StethoscopeIcon = icon(Stethoscope);
export const BuildingIcon = icon(Building2);
export const HomeIcon = icon(House);
export const ClockIcon = icon(Clock);
export const MapPinIcon = icon(MapPin);
export const XIcon = icon(X);
export const PlusIcon = icon(Plus);
export const LogOutIcon = icon(LogOut);
export const MonitorIcon = icon(Monitor);
export const AlertIcon = icon(TriangleAlert);
export const InfoIcon = icon(Info);
export const SettingsIcon = icon(Settings);
export const UsersIcon = icon(Users);
export const ChartIcon = icon(ChartColumn);
export const PhoneIcon = icon(Phone);
export const PrintIcon = icon(Printer);
export const ShieldIcon = icon(ShieldCheck);
export const PulseIcon = icon(Activity);
export const HeartPulseIcon = icon(HeartPulse);
export const LanguagesIcon = icon(Languages);
export const LockIcon = icon(LockKeyhole);
export const EyeIcon = icon(Eye);
export const EyeOffIcon = icon(EyeOff);
export const LinkIcon = icon(Link2);
export const EditIcon = icon(Pencil);
export const PlayIcon = icon(Play);
export const ExternalIcon = icon(SquareArrowOutUpRight);
export const TrashIcon = icon(Trash2);
export const UserCheckIcon = icon(UserCheck);
export const UserCogIcon = icon(UserCog);
export const UserXIcon = icon(UserX);
export const WrenchIcon = icon(Wrench);
export const KeyIcon = icon(KeyRound);
export const ChevronIcon = icon(ChevronRight);
