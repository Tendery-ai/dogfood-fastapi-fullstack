import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import { UserRoundPen } from "lucide-react"
import { useState } from "react"

import { type ItemPublic, ItemsService, UsersService } from "@/client"
import { Button } from "@/components/ui/button"
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { DropdownMenuItem } from "@/components/ui/dropdown-menu"
import { Label } from "@/components/ui/label"
import { LoadingButton } from "@/components/ui/loading-button"
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select"
import useCustomToast from "@/hooks/useCustomToast"
import { handleError } from "@/utils"

interface TransferItemProps {
  item: ItemPublic
  onSuccess: () => void
}

/** Superuser-only: reassign an item to another active user. */
const TransferItem = ({ item, onSuccess }: TransferItemProps) => {
  const [isOpen, setIsOpen] = useState(false)
  const [newOwnerId, setNewOwnerId] = useState<string>("")
  const queryClient = useQueryClient()
  const { showSuccessToast, showErrorToast } = useCustomToast()

  const { data: users } = useQuery({
    queryKey: ["users", "transfer-targets"],
    queryFn: () => UsersService.readUsers({ skip: 0, limit: 100 }),
    enabled: isOpen,
  })
  const targets = (users?.data ?? []).filter(
    (u) => u.is_active && u.id !== item.owner_id,
  )

  const mutation = useMutation({
    mutationFn: (ownerId: string) =>
      ItemsService.transferItem({
        id: item.id,
        requestBody: { new_owner_id: ownerId },
      }),
    onSuccess: () => {
      showSuccessToast("The item was transferred successfully")
      setIsOpen(false)
      setNewOwnerId("")
      onSuccess()
    },
    onError: handleError.bind(showErrorToast),
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ["items"] })
    },
  })

  return (
    <Dialog open={isOpen} onOpenChange={setIsOpen}>
      <DropdownMenuItem
        onSelect={(e) => e.preventDefault()}
        onClick={() => setIsOpen(true)}
      >
        <UserRoundPen />
        Transfer Item
      </DropdownMenuItem>
      <DialogContent className="sm:max-w-md">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (newOwnerId) mutation.mutate(newOwnerId)
          }}
        >
          <DialogHeader>
            <DialogTitle>Transfer Item</DialogTitle>
            <DialogDescription>
              Reassign this item to another active user.
            </DialogDescription>
          </DialogHeader>
          <div className="grid gap-2 py-4">
            <Label htmlFor="new-owner">New owner</Label>
            <Select value={newOwnerId} onValueChange={setNewOwnerId}>
              <SelectTrigger id="new-owner" className="w-full">
                <SelectValue placeholder="Select a user" />
              </SelectTrigger>
              <SelectContent>
                {targets.map((u) => (
                  <SelectItem key={u.id} value={u.id}>
                    {u.email}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline" disabled={mutation.isPending}>
                Cancel
              </Button>
            </DialogClose>
            <LoadingButton
              type="submit"
              loading={mutation.isPending}
              disabled={!newOwnerId}
            >
              Transfer
            </LoadingButton>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}

export default TransferItem
