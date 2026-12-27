export type GroupRole =
  | 'organizer'
  | 'co_organizer'
  | 'player'

export interface Group {
  id: string
  name: string
  description: string | null
  created_by: string
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface GroupListItem extends Group {
  role: GroupRole
}

export interface GroupListResponse {
  items: GroupListItem[]
  total: number
}

export interface GroupCreateRequest {
  name: string
  description?: string | null
}

export interface GroupUpdateRequest {
  name?: string
  description?: string | null
}

export interface GroupMember {
  id: string
  group_id: string
  user_id: string
  role: GroupRole
  is_active: boolean
  joined_at: string
  updated_at: string
}

export interface GroupMemberListItem extends GroupMember {
  first_name: string
  last_name: string
  display_name: string
}

export interface GroupMemberListResponse {
  items: GroupMemberListItem[]
  total: number
}

export type GroupMemberAddRequest =
  | {
      user_id: string
      email?: never
      role?: GroupRole
    }
  | {
      email: string
      user_id?: never
      role?: GroupRole
    }

export interface GroupMemberRoleUpdateRequest {
  role: GroupRole
}
