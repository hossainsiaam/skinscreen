/**
 * Camera / gallery picking and on-phone resizing.
 *
 * The square crop (aspect 1:1) helps the user frame the affected skin, and
 * matches the 224x224 square the model sees. The photo is then resized to at
 * most 1024 px and re-saved as JPEG, which also drops the phone's EXIF data
 * (such as GPS location) before anything leaves the phone.
 */
import { ImageManipulator, SaveFormat } from 'expo-image-manipulator';
import * as ImagePicker from 'expo-image-picker';

import { config } from './config';

export type PickedImage = { uri: string; width: number; height: number };

export class PickError extends Error {}

export async function pickImage(source: 'camera' | 'library'): Promise<PickedImage | null> {
  const options: ImagePicker.ImagePickerOptions = {
    mediaTypes: ['images'],
    allowsEditing: true,
    aspect: [1, 1],
    quality: 1,
    exif: false,
  };

  let result: ImagePicker.ImagePickerResult;
  if (source === 'camera') {
    const perm = await ImagePicker.requestCameraPermissionsAsync();
    if (!perm.granted) {
      throw new PickError('Camera permission is needed to take a photo. You can allow it in your phone settings.');
    }
    result = await ImagePicker.launchCameraAsync(options);
  } else {
    result = await ImagePicker.launchImageLibraryAsync(options);
  }
  if (result.canceled || !result.assets?.length) return null;

  const asset = result.assets[0];
  return prepareForUpload(asset.uri, asset.width, asset.height);
}

export async function prepareForUpload(uri: string, width: number, height: number): Promise<PickedImage> {
  const ctx = ImageManipulator.manipulate(uri);
  const max = config.uploadMaxSide;
  if (width > max || height > max) {
    ctx.resize(width >= height ? { width: max } : { height: max });
  }
  const rendered = await ctx.renderAsync();
  const saved = await rendered.saveAsync({ format: SaveFormat.JPEG, compress: 0.9 });
  return { uri: saved.uri, width: saved.width, height: saved.height };
}
