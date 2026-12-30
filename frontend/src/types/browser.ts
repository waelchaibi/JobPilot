export type JobPilotBrowser = {
  status: string;
  login_state: string;
  current_url: string | null;
  current_host: string | null;
  lock_owner: string | null;
  locked: boolean;
  last_error_code: string | null;
  last_error_summary: string | null;
  disclaimer: string;
  supported_platform: boolean;
  synthetic_portal_only: boolean;
  updated_at: string | null;
};
