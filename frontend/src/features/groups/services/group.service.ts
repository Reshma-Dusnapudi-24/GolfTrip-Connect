import { apiClient } from '../../../api/client'

import type {
  Group,
  GroupListResponse,
  GroupCreateRequest,
  GroupUpdateRequest,
  GroupMember,
  GroupMemberListResponse,
  GroupMemberAddRequest,
  GroupMemberRoleUpdateRequest,
} from '../types/group.types'

const GROUPS_URL = '/api/groups'

export const groupService = {

  async listMyGroups(): Promise<GroupListResponse> {
    const response = await apiClient.get<GroupListResponse>(
      GROUPS_URL,
    )

    return response.data
  },

  async createGroup(
    data: GroupCreateRequest,
  ): Promise<Group> {
    const response = await apiClient.post<Group>(
      GROUPS_URL,
      data,
    )

    return response.data
  },

  async getGroup(
    groupId: string,
  ): Promise<Group> {
    const response = await apiClient.get<Group>(
      `${GROUPS_URL}/${groupId}`,
    )

    return response.data
  },

  async updateGroup(
    groupId: string,
    data: GroupUpdateRequest,
  ): Promise<Group> {
    const response = await apiClient.patch<Group>(
      `${GROUPS_URL}/${groupId}`,
      data,
    )

    return response.data
  },

  async deactivateGroup(
    groupId: string,
  ): Promise<Group> {
    const response = await apiClient.delete<Group>(
      `${GROUPS_URL}/${groupId}`,
    )

    return response.data
  },

  async listMembers(
    groupId: string,
  ): Promise<GroupMemberListResponse> {
    const response =
      await apiClient.get<GroupMemberListResponse>(
        `${GROUPS_URL}/${groupId}/members`,
      )

    return response.data
  },

  async addMember(
    groupId: string,
    data: GroupMemberAddRequest,
  ): Promise<GroupMember> {
    const response = await apiClient.post<GroupMember>(
      `${GROUPS_URL}/${groupId}/members`,
      data,
    )

    return response.data
  },

  async updateMemberRole(
    groupId: string,
    userId: string,
    data: GroupMemberRoleUpdateRequest,
  ): Promise<GroupMember> {
    const response = await apiClient.patch<GroupMember>(
      `${GROUPS_URL}/${groupId}/members/${userId}`,
      data,
    )

    return response.data
  },

  async removeMember(
    groupId: string,
    userId: string,
    revokeTrips: string[] = [],
  ): Promise<GroupMember> {
    const query = revokeTrips.map((id) => `revoke_trip=${id}`).join('&')
    const response = await apiClient.delete<GroupMember>(
      `${GROUPS_URL}/${groupId}/members/${userId}${query && `?${query}`}`,
    )

    return response.data
  },
}
