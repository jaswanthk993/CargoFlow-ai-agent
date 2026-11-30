import { Badge } from '@/components/ui/badge';
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card';
import { useAuth } from '@/context/AuthContext';

export function SettingsPage() {
  const { user } = useAuth();

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-slate-900">Account &amp; Workspace Settings</h1>
        <p className="mt-1 text-sm text-slate-500">
          Authenticated session profile and organization isolation boundary.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Authenticated User Profile</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 text-sm sm:grid-cols-2">
          <div>
            <p className="text-xs font-medium text-slate-500">Full Name</p>
            <p className="mt-1 font-medium text-slate-900">{user?.name}</p>
          </div>
          <div>
            <p className="text-xs font-medium text-slate-500">Email</p>
            <p className="mt-1 font-medium text-slate-900">{user?.email}</p>
          </div>
          <div>
            <p className="text-xs font-medium text-slate-500">RBAC Role</p>
            <div className="mt-1">
              <Badge tone="info">{user?.role}</Badge>
            </div>
          </div>
          <div>
            <p className="text-xs font-medium text-slate-500">Organization</p>
            <p className="mt-1 font-medium text-slate-900">
              {user?.organization?.name} ({user?.organization?.organization_type})
            </p>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
