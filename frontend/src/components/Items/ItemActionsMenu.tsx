import { EllipsisVertical } from "lucide-react"
import { useState } from "react"

import type { ItemPublic } from "@/client"
import { Button } from "@/components/ui/button"
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import useAuth from "@/hooks/useAuth"
import ArchiveItem from "../Items/ArchiveItem"
import DeleteItem from "../Items/DeleteItem"
import EditItem from "../Items/EditItem"
import TransferItem from "../Items/TransferItem"

interface ItemActionsMenuProps {
  item: ItemPublic
}

export const ItemActionsMenu = ({ item }: ItemActionsMenuProps) => {
  const [open, setOpen] = useState(false)
  const { user: currentUser } = useAuth()
  const close = () => setOpen(false)

  return (
    <DropdownMenu open={open} onOpenChange={setOpen}>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="icon">
          <EllipsisVertical />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end">
        <ArchiveItem item={item} onSuccess={close} />
        {!item.is_archived && <EditItem item={item} onSuccess={close} />}
        {currentUser?.is_superuser && (
          <TransferItem item={item} onSuccess={close} />
        )}
        <DropdownMenuSeparator />
        <DeleteItem id={item.id} onSuccess={close} />
      </DropdownMenuContent>
    </DropdownMenu>
  )
}
