import type { Metadata } from "next";
import Image from "next/image";
import { Empty, Head, Panel } from "@/components/admin/parts";
import { ActionButton, ActionForm, Label } from "@/components/admin/ui";
import { GALLERY_CATEGORIES, GALLERY_LABEL } from "@/lib/domain";
import { addPhotosAction, deletePhotoAction, savePhotoAction } from "@/server/admin-actions";
import { requireAdmin } from "@/server/auth";
import { getGallery } from "@/server/catalog";

export const metadata: Metadata = { title: "Галерея" };
const options = GALLERY_CATEGORIES.map((c) => <option key={c} value={c}>{GALLERY_LABEL[c]}</option>);

export default async function GalleryAdmin() {
  await requireAdmin();
  const photos = await getGallery();
  const stock = photos.filter((p) => p.isStock).length;
  return (
    <>
      <Head title="Галерея" />
      {stock > 0 && (
        <div className="mb-3 flex flex-wrap items-center justify-between gap-4 border-l-2 border-gold bg-cream px-5 py-4">
          <p>Временных фото: {stock}. Они сняты не в вашем кафе. Когда загрузите свои, удалите временные.</p>
          <ActionButton confirm="Удалить все временные?" action={deletePhotoAction.bind(null, "stock")}>Удалить временные</ActionButton>
        </div>
      )}
      <Panel title="Добавить фото">
        <ActionForm photos="photos" action={addPhotosAction} submit="Загрузить" reset className="grid gap-4 md:grid-cols-3">
          <Label text="Файлы" hint="Можно выбрать сразу несколько"><input type="file" name="photos" multiple accept="image/jpeg,image/png,image/webp,image/avif" className="field file:mr-4 file:border-0 file:bg-cream file:px-3 file:py-1" /></Label>
          <Label text="Категория"><select name="category" className="field">{options}</select></Label>
          <Label text="Подпись" hint="Помогает поиску и незрячим гостям"><input name="title" className="field" maxLength={120} /></Label>
        </ActionForm>
      </Panel>
      {!photos.length && <div className="mt-3"><Empty>Фотографий пока нет.</Empty></div>}
      <ul className="mt-3 grid gap-3 sm:grid-cols-2 2xl:grid-cols-3">
        {photos.map((p) => (
          <li key={p.id} className="border border-line bg-white p-4">
            <div className="relative aspect-[4/3] bg-cream"><Image src={p.image} alt={p.title} fill sizes="(min-width:1536px) 25vw, 45vw" className="object-cover" />{p.isStock && <span className="demo absolute top-2 left-2">ВРЕМЕННОЕ</span>}</div>
            <ActionForm action={savePhotoAction.bind(null, p.id)} className="mt-4 grid grid-cols-[1fr_5.5rem] gap-3" extra={<ActionButton variant="text" confirm="Удалить?" action={deletePhotoAction.bind(null, p.id)}>Удалить</ActionButton>}>
              <Label text="Подпись" className="col-span-2"><input name="title" className="field" defaultValue={p.title} maxLength={120} /></Label>
              <Label text="Категория"><select name="category" className="field" defaultValue={p.category}>{options}</select></Label>
              <Label text="Порядок"><input name="sort" type="number" min={0} className="field" defaultValue={p.sort} /></Label>
            </ActionForm>
          </li>
        ))}
      </ul>
    </>
  );
}
